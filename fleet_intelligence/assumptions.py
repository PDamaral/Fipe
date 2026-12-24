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
    # Source of each numeric entry, by its path ("classes.van.ipva_rate"). Documentation:
    # it never enters the fingerprint.
    sources: dict[str, str] = field(default_factory=dict)

    def fingerprint(self) -> str:
        """A short hash of every assumption: two Pipeline Runs with the same fingerprint used
        the same catalog."""
        numbers = {k: v for k, v in asdict(self).items() if k != "sources"}
        canonical = json.dumps(numbers, sort_keys=True, default=list)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]

    @classmethod
    def load(cls, path: Path = CATALOG) -> Assumptions:
        """The catalog file. Every numeric entry must carry its source (#29)."""
        return cls.from_dict(
            tomllib.loads(Path(path).read_text(encoding="utf-8")), require_sources=True
        )

    @classmethod
    def from_dict(cls, raw: dict, require_sources: bool = False) -> Assumptions:
        """A catalog as a dict. Entries are plain values or {value, source} tables; with
        `require_sources`, a numeric entry without a source is refused."""
        sources: dict[str, str] = {}
        raw = _unwrap(raw, "", sources, require_sources)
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
            sources=sources,
            implements=implements,
            discount_rate=float(raw["discount_rate"]),
            max_horizon_years=int(raw["max_horizon_years"]),
            history_months=int(raw["history_months"]),
            fuel_prices={k: float(v) for k, v in raw["fuel_prices"].items()},
            classes=classes,
        )


# Configuration, not assumptions: names and lists that choose things rather than measure
# them. They need no source.
CONFIGURATION = {"label", "fipe_vehicle_type", "fipe_model_keywords", "fuel", "vehicle_classes"}


def _unwrap(node: dict, path: str, sources: dict[str, str], require_sources: bool) -> dict:
    """Plain values out of {value, source} entries, collecting the sources by path."""
    plain = {}
    for key, value in node.items():
        entry = f"{path}.{key}" if path else key
        if isinstance(value, dict) and set(value) == {"value", "source"}:
            if not str(value["source"]).strip():
                raise ValueError(f"The catalog entry {entry} has an empty source.")
            sources[entry] = str(value["source"]).strip()
            plain[key] = value["value"]
        elif isinstance(value, dict):
            plain[key] = _unwrap(value, entry, sources, require_sources)
        else:
            if require_sources and key not in CONFIGURATION:
                raise ValueError(
                    f"The catalog entry {entry} has no source: write it as "
                    f"{{ value = ..., source = \"...\" }} (use \"Illustrative: author's "
                    f"estimate\" when there is no public reference)."
                )
            plain[key] = value
    return plain


def catalog_entries(assumptions: Assumptions) -> list[dict]:
    """Every numeric assumption with where it applies, its value and its source (None when a
    catalog built in code gave none), for the warehouse and the agent."""
    rows = [
        _row("Fleet", "discount_rate", assumptions.discount_rate, "discount_rate", assumptions),
        _row("Fleet", "max_horizon_years", assumptions.max_horizon_years, "max_horizon_years",
             assumptions),
        _row("Fleet", "history_months", assumptions.history_months, "history_months",
             assumptions),
    ]
    rows += [
        _row("Fuel prices", fuel, price, f"fuel_prices.{fuel}", assumptions)
        for fuel, price in assumptions.fuel_prices.items()
    ]
    for key, c in assumptions.classes.items():
        rows += [
            _row(c.label, f.name, getattr(c, f.name), f"classes.{key}.{f.name}", assumptions)
            for f in fields(VehicleClassAssumptions)
            if f.name not in CONFIGURATION and f.name != "key"
        ]
    for key, i in assumptions.implements.items():
        rows += [
            _row(i.label, f.name, getattr(i, f.name), f"implements.{key}.{f.name}", assumptions)
            for f in fields(ImplementAssumptions)
            if f.name not in CONFIGURATION and f.name != "key"
        ]
    return rows


def _row(scope: str, name: str, value, entry: str, assumptions: Assumptions) -> dict:
    shown = "-".join(str(v) for v in value) if isinstance(value, tuple) else str(value)
    return {
        "entry": entry,
        "scope": scope,
        "name": name,
        "value": shown,
        "source": assumptions.sources.get(entry),
    }
