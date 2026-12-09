from pathlib import Path

import pytest

from onboard.cli import main
from onboard.dryrun import dry_run, split_events, to_python_format
from onboard.lint import lint
from onboard.render import render_all
from onboard.spec import SpecError, load_spec, parse_spec

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specs" / "example_app.yaml"


def _st(spec, name):
    return next(s for s in spec.sourcetypes if s.name == name)


def test_example_spec_lints_clean():
    assert [f for f in lint(load_spec(SPEC)) if f.level == "error"] == []


def test_render_contains_great_eight_and_nullqueue():
    files = render_all(load_spec(SPEC))
    props = files["props.conf"]
    for key in ("SHOULD_LINEMERGE = false", "LINE_BREAKER", "TIME_PREFIX", "TIME_FORMAT",
                "MAX_TIMESTAMP_LOOKAHEAD", "TRUNCATE"):
        assert key in props
    assert "FORMAT = nullQueue" in files["transforms.conf"]
    assert "[acme_app_json_setnull]" in files["transforms.conf"]
    assert "TRANSFORMS-null = acme_app_json_setnull" in props
    assert "sourcetype = acme:firewall" in files["inputs.conf"]


def test_dryrun_json_drops_debug_and_parses_timestamps():
    spec = load_spec(SPEC)
    text = (ROOT / "samples" / "acme_app.log").read_text()
    rep = dry_run(text, _st(spec, "acme:app:json"))
    assert rep.dropped == 1
    assert rep.events == 3
    assert rep.timestamp_rate == 1.0


def test_dryrun_firewall_extractions():
    spec = load_spec(SPEC)
    text = (ROOT / "samples" / "acme_fw.log").read_text()
    rep = dry_run(text, _st(spec, "acme:firewall"))
    assert rep.extraction_hits == {"fw_action": 3, "fw_src_dest": 3}


def test_split_events_multiline():
    text = "2026-01-01 a\n  stack line\n2026-01-02 b\n"
    assert len(split_events(text, r"([\r\n]+)(?=\d{4}-)")) == 2


def test_splunk_subseconds_translated():
    assert to_python_format("%H:%M:%S.%3N") == "%H:%M:%S.%f"


def test_lint_flags_bad_settings():
    spec = parse_spec({"app": "x", "sourcetypes": [{
        "name": "bad", "index": "main", "line_breaker": "[\\r\\n]+", "should_linemerge": True,
        "extractions": [{"name": "nogroup", "regex": "foo=\\w+"}],
        "masks": [{"name": "m", "sed": "bogus"}]}]})
    msgs = " ".join(str(f) for f in lint(spec))
    assert "capture group" in msgs
    assert "SHOULD_LINEMERGE" in msgs
    assert "named capture group" in msgs
    assert "SEDCMD-m" in msgs
    assert "TIME_FORMAT" in msgs


@pytest.mark.parametrize("bad", [
    {},
    {"app": "x", "sourcetypes": []},
    {"app": "x", "sourcetypes": [{"name": "a", "index": "Bad Index"}]},
    {"app": "x", "sourcetypes": [{"name": "a", "index": "ok", "typo_key": 1}]},
    {"app": "x", "sourcetypes": [{"name": "a", "index": "ok"}, {"name": "a", "index": "ok"}]},
])
def test_invalid_specs_raise(bad):
    with pytest.raises(SpecError):
        parse_spec(bad)


def test_cli_render_writes_files(tmp_path):
    assert main(["render", str(SPEC), "--out", str(tmp_path)]) == 0
    local = tmp_path / "TA-acme-onboarding" / "local"
    assert (local / "props.conf").exists()
    assert (local / "inputs.conf").exists()


def test_cli_dryrun_fails_below_threshold(tmp_path):
    sample = tmp_path / "s.log"
    sample.write_text("no timestamp here\nnor here\n")
    assert main(["dryrun", str(SPEC), "acme:firewall", str(sample)]) == 1
