"""Load and validate a sourcetype onboarding spec (YAML)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml

INDEX_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")


class SpecError(ValueError):
    """Raised when a spec file is structurally invalid."""


@dataclass
class Extraction:
    name: str
    regex: str


@dataclass
class Mask:
    name: str
    sed: str  # e.g. s/\d{3}-\d{2}-\d{4}/XXX-XX-XXXX/g


@dataclass
class Sourcetype:
    name: str
    index: str
    monitor: Optional[str] = None
    line_breaker: str = r"([\r\n]+)"
    should_linemerge: bool = False
    time_prefix: Optional[str] = None
    time_format: Optional[str] = None
    max_timestamp_lookahead: Optional[int] = None
    truncate: int = 10000
    tz: Optional[str] = None
    kv_mode: str = "none"
    extractions: List[Extraction] = field(default_factory=list)
    masks: List[Mask] = field(default_factory=list)
    drop_regex: Optional[str] = None  # events matching are routed to nullQueue


@dataclass
class Spec:
    app: str
    sourcetypes: List[Sourcetype]


def _require(d: dict, key: str, ctx: str):
    if key not in d or d[key] in (None, ""):
        raise SpecError(f"{ctx}: missing required key '{key}'")
    return d[key]


def parse_spec(data: dict) -> Spec:
    if not isinstance(data, dict):
        raise SpecError("spec root must be a mapping")
    app = _require(data, "app", "spec")
    raw_sts = _require(data, "sourcetypes", "spec")
    if not isinstance(raw_sts, list) or not raw_sts:
        raise SpecError("spec: 'sourcetypes' must be a non-empty list")

    sts: List[Sourcetype] = []
    for i, raw in enumerate(raw_sts):
        ctx = f"sourcetypes[{i}]"
        name = _require(raw, "name", ctx)
        index = _require(raw, "index", ctx)
        if not INDEX_NAME_RE.match(index):
            raise SpecError(f"{ctx}: invalid index name '{index}' (lowercase letters, digits, _ and - only)")
        exts = [Extraction(**e) for e in raw.get("extractions", [])]
        masks = [Mask(**m) for m in raw.get("masks", [])]
        known = {k for k in Sourcetype.__dataclass_fields__} - {"extractions", "masks"}
        unknown = set(raw) - known - {"extractions", "masks"}
        if unknown:
            raise SpecError(f"{ctx}: unknown keys {sorted(unknown)}")
        kwargs = {k: v for k, v in raw.items() if k in known}
        sts.append(Sourcetype(**kwargs, extractions=exts, masks=masks))
        if name in [s.name for s in sts[:-1]]:
            raise SpecError(f"{ctx}: duplicate sourcetype '{name}'")
    return Spec(app=app, sourcetypes=sts)


def load_spec(path: str | Path) -> Spec:
    with open(path, "r", encoding="utf-8") as fh:
        return parse_spec(yaml.safe_load(fh))
