"""The assumptions catalog: every numeric entry carries its source (#29)."""

from dataclasses import fields

import pytest

from fleet_intelligence.assumptions import (
    CATALOG,
    Assumptions,
    ImplementAssumptions,
    VehicleClassAssumptions,
)

CONFIGURATION = {"key", "label", "fipe_vehicle_type", "fipe_model_keywords", "fuel",
                 "vehicle_classes"}


def test_every_numeric_entry_of_the_catalog_has_a_source():
    catalog = Assumptions.load()

    expected = {"discount_rate", "max_horizon_years", "history_months"}
    expected |= {f"fuel_prices.{fuel}" for fuel in catalog.fuel_prices}
    for key in catalog.classes:
        expected |= {f"classes.{key}.{f.name}" for f in fields(VehicleClassAssumptions)
                     if f.name not in CONFIGURATION}
    for key in catalog.implements:
        expected |= {f"implements.{key}.{f.name}" for f in fields(ImplementAssumptions)
                     if f.name not in CONFIGURATION}

    assert set(catalog.sources) == expected
    assert all(source.strip() for source in catalog.sources.values())
    assert "Sefaz-SP" in catalog.sources["classes.light_utility.ipva_rate"]
    assert catalog.classes["light_utility"].ipva_rate == 0.02


def test_the_loader_refuses_an_entry_without_a_source(tmp_path):
    text = CATALOG.read_text(encoding="utf-8")
    start = text.index("[classes.light_utility]")
    line_start = text.index("licensing_cost = {", start)
    line_end = text.index("\n", line_start)
    broken = tmp_path / "assumptions.toml"
    broken.write_text(text[:line_start] + "licensing_cost = 174.08" + text[line_end:],
                      encoding="utf-8")

    with pytest.raises(ValueError, match=r"classes\.light_utility\.licensing_cost"):
        Assumptions.load(broken)


def test_the_fingerprint_follows_the_numbers_not_the_sources(tmp_path):
    text = CATALOG.read_text(encoding="utf-8")
    reworded = tmp_path / "reworded.toml"
    reworded.write_text(text.replace("Detran-SP 2026 licensing fee", "Detran-SP fee (2026)"),
                        encoding="utf-8")
    renumbered = tmp_path / "renumbered.toml"
    renumbered.write_text(text.replace("value = 174.08", "value = 180.0", 1), encoding="utf-8")

    original = Assumptions.load().fingerprint()
    assert Assumptions.load(reworded).fingerprint() == original
    assert Assumptions.load(renumbered).fingerprint() != original


def test_a_catalog_built_in_code_may_use_plain_values():
    from tests.test_tools import GOLDEN_CATALOG

    catalog = Assumptions.from_dict(GOLDEN_CATALOG)

    assert catalog.classes["light_utility"].licensing_cost == 200.0
    assert catalog.sources == {}


def test_the_agent_reads_each_assumption_with_its_value_and_source(catalog_warehouse):
    from fleet_intelligence.tools import get_assumptions
    from fleet_intelligence.warehouse import connect

    path, _ = catalog_warehouse
    with connect(path) as con:
        light = get_assumptions(con, "light utility")
        everything = get_assumptions(con)
        with pytest.raises(LookupError, match="Heavy Truck"):
            get_assumptions(con, "Spaceship")

    by_name = {a["name"]: a for a in light["assumptions"]}
    assert by_name["ipva_rate"]["value"] == "0.02"
    assert "Sefaz-SP" in by_name["ipva_rate"]["source"]
    assert by_name["age_range"]["value"] == "1-10"
    assert "tune it to the business" in light["note"]
    assert len(everything["assumptions"]) == len(Assumptions.load().sources)
    assert all(not a["source"].startswith("No source") for a in everything["assumptions"])
    assert light["pipeline_run"]["fleet"] == "synthetic"
    assert light["pipeline_run"]["seed"] == 42
