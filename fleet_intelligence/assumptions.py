"""The assumptions catalog: every parameter of the synthetic Fleet and the cost model."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CATALOG = Path(__file__).with_name("assumptions.toml")


@dataclass(frozen=True)
class VehicleClassAssumptions:
    key: str
    label: str
    fipe_vehicle_type: str
    fipe_model_keywords: tuple[str, ...]
    fleet_size: int
    age_range: tuple[int, int]
    ipva_rate: float
    insurance_rate: float
    licensing_cost: float


@dataclass(frozen=True)
class Assumptions:
    discount_rate: float
    classes: dict[str, VehicleClassAssumptions]

    @classmethod
    def load(cls, path: Path = CATALOG) -> Assumptions:
        return cls.from_dict(tomllib.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_dict(cls, raw: dict) -> Assumptions:
        classes = {
            key: VehicleClassAssumptions(
                key=key,
                label=values["label"],
                fipe_vehicle_type=values["fipe_vehicle_type"],
                fipe_model_keywords=tuple(values["fipe_model_keywords"]),
                fleet_size=int(values["fleet_size"]),
                age_range=(int(values["age_range"][0]), int(values["age_range"][1])),
                ipva_rate=float(values["ipva_rate"]),
                insurance_rate=float(values["insurance_rate"]),
                licensing_cost=float(values["licensing_cost"]),
            )
            for key, values in raw["classes"].items()
        }
        return cls(discount_rate=float(raw["discount_rate"]), classes=classes)
