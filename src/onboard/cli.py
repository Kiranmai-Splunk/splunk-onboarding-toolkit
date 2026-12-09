"""Command-line interface: onboard {lint,render,dryrun}."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .dryrun import dry_run
from .lint import lint
from .render import render_all
from .spec import SpecError, load_spec

log = logging.getLogger("onboard")


def cmd_lint(args) -> int:
    spec = load_spec(args.spec)
    findings = lint(spec)
    for f in findings:
        print(f)
    errors = [f for f in findings if f.level == "error"]
    print(f"{len(errors)} error(s), {len(findings) - len(errors)} warning(s)")
    return 1 if errors else 0


def cmd_render(args) -> int:
    spec = load_spec(args.spec)
    errors = [f for f in lint(spec) if f.level == "error"]
    if errors:
        for f in errors:
            print(f, file=sys.stderr)
        return 1
    out = Path(args.out) / spec.app / "local"
    out.mkdir(parents=True, exist_ok=True)
    for name, body in render_all(spec).items():
        if body.strip():
            (out / name).write_text(body, encoding="utf-8")
            log.info("wrote %s", out / name)
    print(f"Rendered app '{spec.app}' to {out}")
    return 0


def cmd_dryrun(args) -> int:
    spec = load_spec(args.spec)
    st = next((s for s in spec.sourcetypes if s.name == args.sourcetype), None)
    if st is None:
        print(f"sourcetype '{args.sourcetype}' not in spec", file=sys.stderr)
        return 2
    text = Path(args.sample).read_text(encoding="utf-8", errors="replace")
    rep = dry_run(text, st)
    print(rep.summary())
    return 0 if rep.timestamp_rate >= args.min_ts_rate else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="onboard", description=__doc__)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("lint", help="check a spec against onboarding best practices")
    a.add_argument("spec")
    a.set_defaults(func=cmd_lint)

    b = sub.add_parser("render", help="write inputs/props/transforms.conf for a spec")
    b.add_argument("spec")
    b.add_argument("--out", default="out")
    b.set_defaults(func=cmd_render)

    c = sub.add_parser("dryrun", help="test line breaking, timestamps and extractions on a sample")
    c.add_argument("spec")
    c.add_argument("sourcetype")
    c.add_argument("sample")
    c.add_argument("--min-ts-rate", type=float, default=0.99,
                   help="fail if fewer than this share of events get a timestamp (default 0.99)")
    c.set_defaults(func=cmd_dryrun)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        return args.func(args)
    except (SpecError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
