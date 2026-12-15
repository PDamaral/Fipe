"""Seeded synthetic Fleet generator (ADR 0002).

Every Vehicle is drawn from a real FIPE Model in the FIPE Snapshot that has a price at
0 km and at every age up to the Vehicle's own, so its whole cost history can be priced.
"""

from __future__ import annotations

import random
import string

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
