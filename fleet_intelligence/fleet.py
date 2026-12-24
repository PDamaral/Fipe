"""Seeded synthetic Fleet generator (ADR 0002).

Every Vehicle is drawn from a real FIPE Model in the FIPE Snapshot that has a price at
0 km and at every age up to the Vehicle's own, so its whole cost history can be priced.
"""

from __future__ import annotations

import random
import string

import numpy as np
import pandas as pd

from fleet_intelligence.assumptions import Assumptions, VehicleClassAssumptions


def generate_fleet(
    prices: pd.DataFrame, snapshot_date: str, assumptions: Assumptions, seed: int
) -> list[dict]:
    """The same seed, assumptions and FIPE Snapshot always give the same Fleet."""
    rng = random.Random(seed)
    snapshot_year = int(snapshot_date[:4])
    plates: set[str] = set()
    fleet = []
    for key in sorted(assumptions.classes):
        vehicle_class = assumptions.classes[key]
        options = _priceable_models(prices, snapshot_year, vehicle_class)
        if not options:
            raise ValueError(
                f"No FIPE Model in the snapshot can be priced for {vehicle_class.label}: "
                f"check fipe_model_keywords and age_range in the assumptions catalog."
            )
        for _ in range(vehicle_class.fleet_size):
            codigo_fipe, combustivel, age = rng.choice(options)
            fleet.append(
                {
                    "plate": _new_plate(rng, plates),
                    "vehicle_class": key,
                    "codigo_fipe": codigo_fipe,
                    "combustivel": combustivel,
                    "ano_modelo": snapshot_year - age,
                }
            )
    return fleet


def _priceable_models(
    prices: pd.DataFrame, snapshot_year: int, vehicle_class: VehicleClassAssumptions
) -> list[tuple[str, str, int]]:
    """(codigo_fipe, combustivel, age) choices with a FIPE Price at every age from 0 to age."""
    pattern = "|".join(vehicle_class.fipe_model_keywords)
    candidates = prices[
        (prices["tipo_veiculo"] == vehicle_class.fipe_vehicle_type)
        & prices["modelo"].str.contains(pattern, case=False, regex=True)
    ]
    low, high = vehicle_class.age_range
    options = []
    for (codigo_fipe, combustivel), rows in candidates.groupby(["codigo_fipe", "combustivel"]):
        zero_km = rows["is_zero_km"].astype(bool)
        ages = set((snapshot_year - rows.loc[~zero_km, "ano_modelo"].astype(int)).tolist())
        if not zero_km.any():
            continue
        for age in range(low, high + 1):
            if all(a in ages for a in range(1, age + 1)):
                options.append((str(codigo_fipe), str(combustivel), age))
    return sorted(options)


def _new_plate(rng: random.Random, taken: set[str]) -> str:
    """A unique Mercosul-format plate, such as RIO2A24."""
    while True:
        plate = (
            "".join(rng.choices(string.ascii_uppercase, k=3))
            + rng.choice(string.digits)
            + rng.choice(string.ascii_uppercase)
            + "".join(rng.choices(string.digits, k=2))
        )
        if plate not in taken:
            taken.add(plate)
            return plate


def generate_history(
    fleet: list[dict], snapshot_date: str, assumptions: Assumptions, seed: int
) -> list[dict]:
    """Monthly operating history for each Vehicle, over the catalog's history window (or
    since the Vehicle's model year, if younger), up to the month before the snapshot.

    Each Vehicle gets its own usage, fuel efficiency and wear: wear scales Corrective
    Maintenance and Downtime, so some Vehicles run well above their class and some below.
    """
    rng = np.random.default_rng(seed)
    end = pd.Period(snapshot_date[:7], freq="M") - 1
    start = end - (assumptions.history_months - 1)
    history = []
    for vehicle in fleet:
        c = assumptions.classes[vehicle["vehicle_class"]]
        fuel_price = assumptions.fuel_prices[c.fuel]
        usage = rng.normal(1.0, 0.10)
        efficiency = rng.normal(1.0, 0.05)
        wear = rng.lognormal(0.0, 0.30)
        new = pd.Period(f"{vehicle['ano_modelo']}-01", freq="M")
        first = max(start, new)
        # The odometer before the window: its usual mileage for every month since new.
        odometer = c.km_per_month * usage * (first - new).n
        for month in pd.period_range(first, end, freq="M"):
            t = month.year - vehicle["ano_modelo"] + 1
            km = max(0.0, c.km_per_month * usage * rng.normal(1.0, 0.10))
            liters = (
                km / c.km_per_liter * (1 + c.consumption_worsening_per_year) ** (t - 1)
                / efficiency
            )
            expected_corrective = (
                km * c.corrective_cost_per_km_new * (1 + c.corrective_growth_per_year) ** (t - 1)
                * wear
            )
            expected_downtime = (
                c.downtime_days_per_year_new * (1 + c.downtime_growth_per_year) ** (t - 1)
                / 12 * wear
            )
            odometer += km
            history.append(
                {
                    "plate": vehicle["plate"],
                    "month": str(month),
                    "km": round(km, 1),
                    "odometer_km": round(odometer, 1),
                    "fuel_liters": round(liters, 2),
                    "fuel_cost": round(liters * fuel_price, 2),
                    "preventive_cost": round(
                        km * c.preventive_cost_per_km * rng.normal(1.0, 0.10), 2
                    ),
                    # Corrective Maintenance is lumpy: a gamma draw with the expected cost as its mean.
                    "corrective_cost": round(
                        rng.gamma(2.0, expected_corrective / 2.0) if expected_corrective else 0.0,
                        2,
                    ),
                    "tire_cost": round(km * c.tire_cost_per_km * rng.normal(1.0, 0.10), 2),
                    "downtime_days": float(rng.poisson(expected_downtime)),
                }
            )
    return history


def generate_implements(
    fleet: list[dict], snapshot_date: str, assumptions: Assumptions, seed: int
) -> list[dict]:
    """Implements on the Fleet's Vehicles. Most came with their Vehicle; some were moved onto
    it from an earlier chassis, so an Implement can be older than the Vehicle carrying it."""
    rng = np.random.default_rng(seed)
    snapshot_year = int(snapshot_date[:4])
    implements = []
    for key in sorted(assumptions.implements):
        implement = assumptions.implements[key]
        prefix = "".join(word[0] for word in implement.label.split()).upper()
        for vehicle in fleet:
            if vehicle["vehicle_class"] not in implement.vehicle_classes:
                continue
            if rng.random() >= implement.share_of_vehicles:
                continue
            installed = vehicle["ano_modelo"]
            if rng.random() < 0.3:
                installed -= int(rng.integers(1, 5))  # moved from a previous chassis
            implements.append(
                {
                    "implement_id": f"{prefix}-{len(implements) + 1:03d}",
                    "plate": vehicle["plate"],
                    "implement_type": key,
                    "installed_year": min(installed, snapshot_year),
                }
            )
    return implements
