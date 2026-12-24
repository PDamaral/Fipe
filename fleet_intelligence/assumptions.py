"""The assumptions catalog: every parameter of the synthetic Fleet and the cost model."""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import asdict, dataclass, field, fields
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
    km_per_month: float
    fuel: str
    km_per_liter: float
    consumption_worsening_per_year: float
    preventive_cost_per_km: float
    corrective_cost_per_km_new: float
    corrective_growth_per_year: float
    tire_cost_per_km: float
    downtime_days_per_year_new: float
    downtime_growth_per_year: float
    rental_day_rate: float
    ipva_rate: float
    insurance_rate: float
    licensing_cost: float

    def as_row(self) -> dict:
        """The cost-model parameters as one flat row for the warehouse."""
        row = asdict(self)
        for listed in ("fipe_model_keywords", "age_range", "fleet_size", "fipe_vehicle_type"):
            row.pop(listed)
        row["vehicle_class"] = row.pop("key")
        return row


@dataclass(frozen=True)
class ImplementAssumptions:
    key: str
    label: str
    vehicle_classes: tuple[str, ...]
    share_of_vehicles: float
    new_price: float
    useful_life_years: int
    maintenance_rate: float
    maintenance_growth_per_year: float
    transfer_cost: float
    resale_factor: float

    def as_row(self) -> dict:
        row = asdict(self)
        row.pop("vehicle_classes")
        row.pop("share_of_vehicles")
        row["implement_type"] = row.pop("key")
        return row


@dataclass(frozen=True)
class Assumptions:
    discount_rate: float
    max_horizon_years: int
    history_months: int
    fuel_prices: dict[str, float]
    classes: dict[str, VehicleClassAssumptions]
    implements: dict[str, ImplementAssumptions] = field(default_factory=dict)

    def fingerprint(self) -> str:
        """A short hash of every assumption: two Pipeline Runs with the same fingerprint used
        the same catalog."""
        canonical = json.dumps(asdict(self), sort_keys=True, default=list)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]

    @classmethod
    def load(cls, path: Path = CATALOG) -> Assumptions:
        return cls.from_dict(tomllib.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_dict(cls, raw: dict) -> Assumptions:
        known = {f.name for f in fields(VehicleClassAssumptions)}
        classes = {}
        for key, values in raw["classes"].items():
            values = {k: v for k, v in values.items() if k in known and k != "key"}
            values["fipe_model_keywords"] = tuple(values["fipe_model_keywords"])
            values["age_range"] = tuple(int(a) for a in values["age_range"])
            classes[key] = VehicleClassAssumptions(key=key, **values)
        unknown_fuels = {c.fuel for c in classes.values()} - set(raw["fuel_prices"])
        if unknown_fuels:
            raise ValueError(f"No fuel price for {sorted(unknown_fuels)} in the catalog.")
        implements = {
            key: ImplementAssumptions(
                key=key,
                label=values["label"],
                vehicle_classes=tuple(values["vehicle_classes"]),
                share_of_vehicles=float(values["share_of_vehicles"]),
                new_price=float(values["new_price"]),
                useful_life_years=int(values["useful_life_years"]),
                maintenance_rate=float(values["maintenance_rate"]),
                maintenance_growth_per_year=float(values["maintenance_growth_per_year"]),
                transfer_cost=float(values["transfer_cost"]),
                resale_factor=float(values["resale_factor"]),
            )
            for key, values in raw.get("implements", {}).items()
        }
        unknown_classes = {
            c for i in implements.values() for c in i.vehicle_classes if c not in classes
        }
        if unknown_classes:
            raise ValueError(f"Implements refer to unknown Vehicle Classes {sorted(unknown_classes)}.")
        return cls(
            implements=implements,
            discount_rate=float(raw["discount_rate"]),
            max_horizon_years=int(raw["max_horizon_years"]),
            history_months=int(raw["history_months"]),
            fuel_prices={k: float(v) for k, v in raw["fuel_prices"].items()},
            classes=classes,
        )
