"""Country (jurisdiction) risk.

The bundled table is an **illustrative sample** of fictional jurisdictions (ISO 3166 user-assigned
codes XA-XZ) so the demo never rates a real country. Point ``VIQ_COUNTRY_TABLE`` at your organisation's
approved source (same JSON shape) to use real data.
"""

import json
import os
from collections.abc import Iterable
from functools import lru_cache
from importlib import resources
from pathlib import Path
from statistics import fmean
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from vendoriq.engine.types import Factor, VendorProfile

SAMPLE_TABLE = "country-risk-sample.json"
Role = Literal["hq", "processing", "subprocessor"]


class Dimension(BaseModel):
    weight: float = Field(gt=0, le=1)
    label: str


class Jurisdiction(BaseModel):
    code: str
    name: str
    region: str
    regime: Literal["comprehensive", "partial", "none"]
    restricted: bool = False
    scores: dict[str, float]


class CountryTable(BaseModel):
    id: str
    version: str
    notice: str
    dimensions: dict[str, Dimension]
    jurisdictions: list[Jurisdiction]

    @model_validator(mode="after")
    def _check(self) -> "CountryTable":
        if abs(sum(d.weight for d in self.dimensions.values()) - 1.0) > 1e-6:
            raise ValueError("dimension weights must sum to 1.0")
        for j in self.jurisdictions:
            if set(j.scores) != set(self.dimensions):
                raise ValueError(f"{j.code}: scores must cover exactly the table dimensions")
        return self

    def get(self, code: str) -> Jurisdiction:
        for j in self.jurisdictions:
            if j.code == code.upper():
                return j
        raise KeyError(f"Unknown jurisdiction code {code!r} (not in table {self.id})")

    def score(self, code: str) -> float:
        j = self.get(code)
        return round(sum(self.dimensions[k].weight * v for k, v in j.scores.items()), 1)


@lru_cache
def load_country_table(path: str | None = None) -> CountryTable:
    path = path or os.environ.get("VIQ_COUNTRY_TABLE")
    if path:
        raw = Path(path).read_text(encoding="utf-8")
    else:
        raw = resources.files("vendoriq").joinpath("data", SAMPLE_TABLE).read_text(encoding="utf-8")
    return CountryTable.model_validate(json.loads(raw))


def footprint(profile: VendorProfile) -> list[tuple[str, Role]]:
    """Every (jurisdiction, role) pair in the vendor's footprint, de-duplicated, HQ first."""
    pairs: list[tuple[str, Role]] = [(profile.locations.hq, "hq")]
    pairs += [(c, "processing") for c in profile.locations.processing]
    pairs += [(c, "subprocessor") for c in profile.locations.subprocessors]
    seen: dict[str, Role] = {}
    for code, role in pairs:
        seen.setdefault(code.upper(), role)
    return list(seen.items())


def country_component(
    profile: VendorProfile, table: CountryTable, model: dict[str, float]
) -> tuple[float, list[Factor], dict[str, bool]]:
    """Exposure = max_weight x riskiest jurisdiction + mean_weight x average of the footprint."""
    places = footprint(profile)
    scores = {code: table.score(code) for code, _ in places}
    worst, mean = max(scores.values()), fmean(scores.values())
    factors = [
        Factor(
            key=f"{role}:{code}",
            label=f"{table.get(code).name} ({role})",
            value=table.get(code).regime,
            points=s,
            weight=0,
            contribution=0,
        )
        for (code, role), s in zip(places, scores.values(), strict=True)
    ]
    base = model["max_weight"] * worst + model["mean_weight"] * mean
    factors.append(
        Factor(
            key="max",
            label="Riskiest jurisdiction",
            value=f"{worst:.1f}",
            points=worst,
            weight=model["max_weight"],
            contribution=round(model["max_weight"] * worst, 1),
        )
    )
    factors.append(
        Factor(
            key="mean",
            label="Footprint average",
            value=f"{mean:.1f}",
            points=round(mean, 1),
            weight=model["mean_weight"],
            contribution=round(model["mean_weight"] * mean, 1),
        )
    )
    jur = [table.get(c) for c, _ in places]
    flags = {
        "restricted": any(j.restricted for j in jur),
        "no_regime": any(j.regime == "none" for j in jur),
    }
    return round(base, 1), factors, flags


def crosses_border(profile: VendorProfile, home: str) -> bool:
    return any(code != home.upper() for code, _ in footprint(profile))


def portfolio_country_view(profiles: Iterable[VendorProfile], table: CountryTable) -> list[dict[str, Any]]:
    """Concentration by jurisdiction across the portfolio (vendors, roles, sensitive-data vendors)."""
    profiles = list(profiles)
    vendors: dict[str, list[dict[str, str]]] = {}
    sensitive: dict[str, int] = {}
    for p in profiles:
        for code, role in footprint(p):
            vendors.setdefault(code, []).append({"ref": p.ref, "name": p.name, "role": role})
            if p.criticality.data_classification in ("confidential", "restricted"):
                sensitive[code] = sensitive.get(code, 0) + 1
    total = max(len(profiles), 1)
    rows = []
    for code, vs in vendors.items():
        j = table.get(code)
        rows.append(
            {
                "code": code,
                "name": j.name,
                "region": j.region,
                "regime": j.regime,
                "restricted": j.restricted,
                "score": table.score(code),
                "dimensions": j.scores,
                "vendors": vs,
                "sensitive_vendors": sensitive.get(code, 0),
                "share_pct": round(100 * len(vs) / total, 1),
            }
        )
    return sorted(rows, key=lambda r: (-r["score"], r["code"]))
