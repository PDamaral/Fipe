"""What a crawl covered, as each FIPE Snapshot records it (story 43)."""

from fleet_intelligence.pipeline import snapshot_scope


def test_every_brand_of_every_vehicle_type_is_the_full_table():
    assert snapshot_scope({"carros": None, "motos": None, "caminhoes": None}) is None


def test_a_crawl_limited_to_some_brands_or_types_is_partial():
    assert snapshot_scope({"carros": ["21", "23"], "caminhoes": None}) == (
        "Partial FIPE crawl: carros brands 21, 23; motos not crawled; caminhoes every brand"
    )


def test_a_crawl_of_the_catalog_models_only_is_partial():
    brands = {"carros": None, "motos": None, "caminhoes": None}

    assert snapshot_scope(brands, catalog_models=True) == (
        "Partial FIPE crawl: carros every brand; motos every brand; caminhoes every brand; "
        "only FIPE Models matching the assumptions catalog's keywords"
    )
