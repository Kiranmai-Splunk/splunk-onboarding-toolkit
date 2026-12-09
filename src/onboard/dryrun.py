"""Dry-run a sourcetype against a sample file before deploying to Splunk.

This is an approximation of Splunk's parsing pipeline, intended to catch the
most common onboarding mistakes (bad line breaking, unparseable timestamps,
extractions that never match) on a laptop, without a Splunk instance.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from .spec import Sourcetype

log = logging.getLogger(__name__)

# Splunk strptime extensions -> Python equivalents (subsecond handling is approximate)
_SPLUNK_TO_PY = [
    ("%3N", "%f"), ("%6N", "%f"), ("%9N", "%f"), ("%N", "%f"),
    ("%Q", "%f"), ("%z", "%z"),
]


def to_python_format(fmt: str) -> str:
    for a, b in _SPLUNK_TO_PY:
        fmt = fmt.replace(a, b)
    return fmt


def _py_regex(rx: str) -> str:
    """Splunk uses PCRE named groups (?<name>...); Python wants (?P<name>...)."""
    return re.sub(r"\(\?<(?![=!])", "(?P<", rx)


def split_events(text: str, line_breaker: str) -> List[str]:
    rx = re.compile(_py_regex(line_breaker))
    events, pos = [], 0
    for m in rx.finditer(text):
        if m.lastindex is None:
            continue
        start, end = m.span(1)
        if start == pos and end == pos:
            continue
        events.append(text[pos:start])
        pos = end
    events.append(text[pos:])
    return [e for e in events if e.strip()]


def parse_timestamp(event: str, st: Sourcetype) -> Optional[datetime]:
    if not st.time_format:
        return None
    start = 0
    if st.time_prefix:
        m = re.search(_py_regex(st.time_prefix), event)
        if not m:
            return None
        start = m.end()
    lookahead = st.max_timestamp_lookahead or 128
    window = event[start:start + lookahead]
    fmt = to_python_format(st.time_format)
    prefix = ""
    if "%Y" not in fmt and "%y" not in fmt:
        # Splunk infers the year for formats like syslog's "%b %d %H:%M:%S";
        # pin one so Python does not have to guess (avoids Feb 29 ambiguity).
        fmt, prefix = "%Y " + fmt, f"{datetime.now().year} "
    # try progressively shorter windows so trailing text does not break strptime
    for end in range(len(window), 0, -1):
        try:
            return datetime.strptime(prefix + window[:end], fmt)
        except ValueError:
            continue
    return None


@dataclass
class DryRunReport:
    sourcetype: str
    events: int = 0
    timestamps_parsed: int = 0
    dropped: int = 0
    truncated: int = 0
    extraction_hits: Dict[str, int] = field(default_factory=dict)
    sample_failures: List[str] = field(default_factory=list)

    @property
    def timestamp_rate(self) -> float:
        return self.timestamps_parsed / self.events if self.events else 0.0

    def summary(self) -> str:
        lines = [
            f"sourcetype: {self.sourcetype}",
            f"  events:            {self.events}",
            f"  dropped (null):    {self.dropped}",
            f"  truncated:         {self.truncated}",
            f"  timestamp parsed:  {self.timestamps_parsed}/{self.events} ({self.timestamp_rate:.0%})",
        ]
        for name, hits in self.extraction_hits.items():
            lines.append(f"  EXTRACT-{name}: {hits}/{self.events}")
        for s in self.sample_failures:
            lines.append(f"  ! no timestamp: {s[:100]!r}")
        return "\n".join(lines)


def dry_run(text: str, st: Sourcetype) -> DryRunReport:
    rep = DryRunReport(sourcetype=st.name)
    drop = re.compile(_py_regex(st.drop_regex)) if st.drop_regex else None
    exts = {e.name: re.compile(_py_regex(e.regex)) for e in st.extractions}
    rep.extraction_hits = {k: 0 for k in exts}
    for ev in split_events(text, st.line_breaker):
        if drop and drop.search(ev):
            rep.dropped += 1
            continue
        if len(ev) > st.truncate:
            rep.truncated += 1
            ev = ev[: st.truncate]
        rep.events += 1
        if parse_timestamp(ev, st):
            rep.timestamps_parsed += 1
        elif len(rep.sample_failures) < 3:
            rep.sample_failures.append(ev)
        for name, rx in exts.items():
            if rx.search(ev):
                rep.extraction_hits[name] += 1
    log.debug("dry run complete for %s: %s events", st.name, rep.events)
    return rep
