# One command to go from nothing to a working warehouse, without Airflow.
# The crawl is limited to the brands of the FIPE Models the assumptions catalog draws from:
#   cars:   Fiat 21, Chevrolet 23, VW 59, Renault 48, Mercedes-Benz 39, Hyundai 26
#   motos:  Honda 80, Yamaha 101
#   trucks: Mercedes-Benz 109, VW 115, Volvo 116, Scania 114
# Only models matching the catalog's keywords are crawled (--catalog-models). For a full
# FIPE Snapshot, run the crawl without it and with BRANDS="carros motos caminhoes".
WAREHOUSE ?= data/fleet_intelligence.duckdb
BRANDS ?= carros=21,23,59,48,39,26 motos=80,101 caminhoes=109,115,116,114

.PHONY: install build crawl warehouse serve demo mcp-config test

install:
	pip install -r requirements-dev.txt

build: crawl warehouse

crawl:
	python -m fleet_intelligence --warehouse $(WAREHOUSE) crawl --catalog-models --brands $(BRANDS)

warehouse:
	python -m fleet_intelligence --warehouse $(WAREHOUSE) build

serve:
	python -m fleet_intelligence --warehouse $(WAREHOUSE) serve

# A scripted Fleet Manager conversation against the real tools; no network, no API key.
# PACE=2 waits 2 s between steps, for recording.
PACE ?= 0
demo:
	python -m fleet_intelligence demo --pace $(PACE)

# The MCP client configuration for this checkout, ready to paste (Claude Desktop, Cursor...).
mcp-config:
	@python -m fleet_intelligence --warehouse $(WAREHOUSE) mcp-config

test:
	ruff check .
	pytest -q
