# One command to go from nothing to a working warehouse, without Airflow.
# The crawl is limited to the brands of the Light Utility models (Fiat, Chevrolet, VW);
# drop BRANDS to crawl the whole table (tens of thousands of requests).
WAREHOUSE ?= data/fleet_intelligence.duckdb
BRANDS ?= 21 23 59

.PHONY: install build crawl warehouse serve test

install:
	pip install -r requirements-dev.txt

build: crawl warehouse

crawl:
	python -m fleet_intelligence --warehouse $(WAREHOUSE) crawl --vehicle-types carros --brands $(BRANDS)

warehouse:
	python -m fleet_intelligence --warehouse $(WAREHOUSE) build

serve:
	python -m fleet_intelligence --warehouse $(WAREHOUSE) serve

test:
	ruff check .
	pytest -q
