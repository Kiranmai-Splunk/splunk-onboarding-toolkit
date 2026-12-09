"""Best-practice checks for onboarding specs.

The checks reflect widely documented Splunk guidance for predictable parsing
("the great eight"): explicit line breaking, no line merging, explicit
timestamp prefix/format/lookahead and a TRUNCATE limit.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from .dryrun import _py_regex
from .spec import Spec


@dataclass
class Finding:
    level: str  # "error" | "warning"
    sourcetype: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level.upper()}] {self.sourcetype}: {self.message}"


def _valid_regex(rx: str) -> bool:
    try:
        re.compile(_py_regex(rx))
        return True
    except re.error:
        return False


def lint(spec: Spec) -> List[Finding]:
    f: List[Finding] = []
    for st in spec.sourcetypes:
        n = st.name
        if st.should_linemerge:
            f.append(Finding("warning", n, "SHOULD_LINEMERGE=true is slow; prefer LINE_BREAKER with SHOULD_LINEMERGE=false"))
        if not _valid_regex(st.line_breaker):
            f.append(Finding("error", n, f"LINE_BREAKER is not a valid regex: {st.line_breaker}"))
        elif "(" not in st.line_breaker:
            f.append(Finding("error", n, "LINE_BREAKER must contain a capture group (the delimiter Splunk discards)"))
        if not st.time_format:
            f.append(Finding("warning", n, "TIME_FORMAT not set; Splunk will guess timestamps (slower, error-prone)"))
        if not st.time_prefix:
            f.append(Finding("warning", n, "TIME_PREFIX not set"))
        elif not _valid_regex(st.time_prefix):
            f.append(Finding("error", n, "TIME_PREFIX is not a valid regex"))
        if st.time_format and not st.max_timestamp_lookahead:
            f.append(Finding("warning", n, "MAX_TIMESTAMP_LOOKAHEAD not set"))
        if not st.truncate or st.truncate <= 0:
            f.append(Finding("error", n, "TRUNCATE must be a positive integer"))
        if st.drop_regex and not _valid_regex(st.drop_regex):
            f.append(Finding("error", n, "drop_regex is not a valid regex"))
        for ex in st.extractions:
            if not _valid_regex(ex.regex):
                f.append(Finding("error", n, f"EXTRACT-{ex.name} is not a valid regex"))
            elif "(?<" not in ex.regex and "(?P<" not in ex.regex:
                f.append(Finding("error", n, f"EXTRACT-{ex.name} has no named capture group"))
        for m in st.masks:
            if not m.sed.startswith("s/") and not m.sed.startswith("y/"):
                f.append(Finding("error", n, f"SEDCMD-{m.name} must start with s/ or y/"))
    return f
