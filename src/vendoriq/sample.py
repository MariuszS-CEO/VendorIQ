"""The fictional Brightpath Cloud (sample) portfolio, resolved to concrete dates.

Sample dates are stored relative to the load date (``-30d`` / ``+45d``) so renewals, reassessment
windows and ageing always look current in a demo. Pass a fixed ``as_of`` for reproducible figures.
"""

import copy
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from importlib import resources
from typing import Any

from vendoriq.engine.types import VendorProfile

_REL = re.compile(r"^([+-]\d+)d$")
PROFILE_FIELDS = set(VendorProfile.model_fields)


@dataclass(frozen=True)
class SampleVendor:
    profile: VendorProfile
    business_owner: str
    status: str
    assessed_on: date
    previous: VendorProfile | None
    previous_assessed_on: date | None
    previous_note: str | None


@lru_cache
def sample_document() -> dict[str, Any]:
    raw = resources.files("vendoriq").joinpath("data", "sample-portfolio.json").read_text(encoding="utf-8")
    doc: dict[str, Any] = json.loads(raw)
    return doc


def resolve_dates(value: Any, as_of: date) -> Any:
    if isinstance(value, dict):
        return {k: resolve_dates(v, as_of) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_dates(v, as_of) for v in value]
    if isinstance(value, str) and (m := _REL.match(value)):
        return (as_of + timedelta(days=int(m.group(1)))).isoformat()
    return value


def _apply(profile: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(profile)
    for path, value in changes.items():
        node = out
        *parents, leaf = path.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = value
    return out


def sample_vendors(as_of: date | None = None) -> list[SampleVendor]:
    as_of = as_of or date.today()
    out = []
    for raw in sample_document()["vendors"]:
        v = resolve_dates(raw, as_of)
        body = {k: v[k] for k in PROFILE_FIELDS if k in v}
        prev = v.get("previous")
        out.append(
            SampleVendor(
                profile=VendorProfile.model_validate(body),
                business_owner=v["business_owner"],
                status=v["status"],
                assessed_on=date.fromisoformat(v["assessed"]),
                previous=VendorProfile.model_validate(_apply(body, prev["changes"])) if prev else None,
                previous_assessed_on=date.fromisoformat(prev["assessed"]) if prev else None,
                previous_note=prev.get("note") if prev else None,
            )
        )
    return out
