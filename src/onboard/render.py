"""Render Splunk .conf stanzas from a Spec."""
from __future__ import annotations

import re
from typing import Dict, List

from .spec import Spec, Sourcetype


def _stanza(header: str, kv: Dict[str, object]) -> str:
    lines = [f"[{header}]"]
    for k, v in kv.items():
        if v is None:
            continue
        if isinstance(v, bool):
            v = "true" if v else "false"
        lines.append(f"{k} = {v}")
    return "\n".join(lines) + "\n"


def render_inputs(spec: Spec) -> str:
    out: List[str] = []
    for st in spec.sourcetypes:
        if st.monitor:
            out.append(_stanza(f"monitor://{st.monitor}", {
                "index": st.index,
                "sourcetype": st.name,
                "disabled": False,
            }))
    return "\n".join(out)


def setnull_name(st: Sourcetype) -> str:
    """transforms.conf stanza name for a sourcetype's nullQueue rule."""
    return re.sub(r"[^A-Za-z0-9_]", "_", st.name) + "_setnull"


def _props_for(st: Sourcetype) -> str:
    kv: Dict[str, object] = {
        "SHOULD_LINEMERGE": st.should_linemerge,
        "LINE_BREAKER": st.line_breaker,
        "TRUNCATE": st.truncate,
        "TIME_PREFIX": st.time_prefix,
        "TIME_FORMAT": st.time_format,
        "MAX_TIMESTAMP_LOOKAHEAD": st.max_timestamp_lookahead,
        "TZ": st.tz,
        "KV_MODE": st.kv_mode,
    }
    for ex in st.extractions:
        kv[f"EXTRACT-{ex.name}"] = ex.regex
    for m in st.masks:
        kv[f"SEDCMD-{m.name}"] = m.sed
    if st.drop_regex:
        kv["TRANSFORMS-null"] = setnull_name(st)
    return _stanza(st.name, kv)


def render_props(spec: Spec) -> str:
    return "\n".join(_props_for(st) for st in spec.sourcetypes)


def render_transforms(spec: Spec) -> str:
    out: List[str] = []
    for st in spec.sourcetypes:
        if st.drop_regex:
            out.append(_stanza(setnull_name(st), {
                "REGEX": st.drop_regex,
                "DEST_KEY": "queue",
                "FORMAT": "nullQueue",
            }))
    return "\n".join(out)


def render_all(spec: Spec) -> Dict[str, str]:
    return {
        "inputs.conf": render_inputs(spec),
        "props.conf": render_props(spec),
        "transforms.conf": render_transforms(spec),
    }
