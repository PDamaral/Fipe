# Fipe

Pipeline that crawls the FIPE table (Brazil's reference price list for new and used vehicles) and keeps every crawl as a dated FIPE Snapshot in a DuckDB warehouse. It is the market-price foundation of **Fleet Intelligence**, which decides when to renew each vehicle of a logistics fleet by its Economic Life (see [`CONTEXT.md`](CONTEXT.md), [`docs/adr/`](docs/adr/) and the [spec](https://github.com/PDamaral/Fipe/issues/4)).

This started as my capstone for the Data Engineering postgrad at PUC Minas (2023). The first version was generated in the Astro Cloud IDE and didn't actually run outside it. In 2026 I rewrote it so it runs anywhere and is tested.

## How it works

```
FIPE API ──> extract (one task per vehicle type, in parallel) ──> staging CSV ──> store ──> FIPE Snapshot (DuckDB)
         ──> load Fleet + assumptions (Fleet kept unless seed or catalog changed) ──> dbt build (models + data tests)
```

- `fipe_pipeline/client.py`: HTTP client with retries, backoff and a delay between calls (the public API rate-limits).
- `fipe_pipeline/extract.py`: walks brands → models → years, normalizes the response (prices become numbers, snake_case columns, 0 km prices flagged with `is_zero_km`) and skips a model if the API fails for it instead of killing the run.
- `fipe_pipeline/snapshots.py`: stores each crawl as a dated FIPE Snapshot. A completed snapshot is never overwritten, re-running the same date is a no-op, and a write that fails midway leaves nothing behind. A crawl limited to some types, brands or the catalog's models records its scope, and every answer based on it says it is partial.
- `dags/fleet_intelligence_dag.py`: the Airflow DAG for the whole Pipeline Run, quarterly at night (02:00 on the 5th of January, April, July and October; `FLEET_PIPELINE_SCHEDULE` changes it). It runs the extracts in parallel, then one task each to write the snapshot (DuckDB allows one writer at a time), load the Fleet and run dbt. A failing data test fails the run. It calls the same functions as `make build` (`fleet_intelligence/pipeline.py`).
- `legacy/Dashboard_FIPE.pbix`: the original Power BI report, kept for history.

## Fleet Intelligence (in progress)

On top of the FIPE Snapshots, a seeded synthetic Fleet (assumptions in `fleet_intelligence/assumptions.toml`, each with a public reference) is modeled with dbt in DuckDB (`transform/`: staging → intermediate → marts), and an MCP server exposes read-only tools over the marts.

```bash
make install
make build    # crawl a FIPE Snapshot (catalog models only) + generate the Fleet + dbt build
make serve    # MCP server over stdio
```

To use it from an MCP client (Claude Desktop, Claude Code, Cursor), point the client at the server:

```json
{
  "mcpServers": {
    "fleet-intelligence": {
      "command": "python",
      "args": ["-m", "fleet_intelligence", "--warehouse", "/absolute/path/to/data/fleet_intelligence.duckdb", "serve"],
      "cwd": "/absolute/path/to/this/repo"
    }
  }
}
```

Every answer says which FIPE Snapshot and which Pipeline Run (build) it is based on. Tools available so far:
- `list_renewal_candidates(year, vehicle_class?)`: the Vehicles whose cost of keeping one more year exceeds the Equivalent Annual Cost of a new Vehicle of the same FIPE Model (their Challenger), biggest savings first, with a transfer-or-buy-new decision for each Implement; Vehicles that can't be evaluated are listed with the reason.
- `get_renewal_plan(first_year, last_year, capital_cap_per_year?)`: Renewals year by year with the net capital each takes (Challenger price, Defender resale, Implement decisions); with a cap, those that don't fit are deferred and go first the next year (ADR 0009), and any that never fit are listed. The uncapped plan is itself a tested mart.
- `preview_operational_event(event)` → `record_operational_event(preview_id)`: the only writes. The Fleet Manager records a maintenance, refuelling or odometer reading; the agent shows the validated preview and records it only after confirmation. Append-only: mistakes are fixed with a correcting event. Events reach the metrics on the next build. `list_operational_events(plate)` shows the record.
- `simulate_scenario(year, discount_rate?, fuel_prices?, km_per_month?)`: what if? Reruns the same dbt cost model on a throwaway copy with those assumptions changed; returns the year's Renewal Candidates and which Economic Lives move, labeled as a simulation. The official metrics never change.
- `get_equivalent_annual_cost_curve(plate)`: the EAC for keeping a Vehicle 1, 2, 3... years, lowest at its Economic Life, **with a chart**.
- `get_class_cost_breakdown()`: average cost per Vehicle-year of each Vehicle Class, by cost component, **with a chart**. (`get_renewal_plan` also returns a chart of capital per year.)
- `get_assumptions(scope?)`: every assumption behind the figures, each with its value and source (a public reference, or marked as the author's illustrative estimate).
- `compare_with_peers(plate)`: a Vehicle's latest complete year against the average of the other Vehicles of its Vehicle Class at the same age, per cost component.
- `explain_vehicle_cost(plate)`: a Vehicle's full cost of ownership per year of life (Depreciation, fuel, Preventive and Corrective Maintenance, tires, Fixed Costs, Downtime Cost), its Equivalent Annual Cost, its Economic Life, how each cost compares with its Vehicle Class, its mileage (latest odometer, km in the last 12 months) and its Implements (costed apart).

The Fleet has 100 Vehicles across seven Vehicle Classes (Motorcycle to Heavy Truck) with five years of monthly operating history. Operating costs follow each class's cost curve, scaled by the Vehicle's own history (ADR 0008), so a Vehicle that wears faster than its class reaches its Economic Life sooner.

## Running the FIPE pipeline

Tests (no network needed: the API is faked; snapshots are tested on SQLite and DuckDB, and the agent tools against a warehouse built by the real dbt project):

```bash
pip install -r requirements-dev.txt
pytest
```

In Airflow 2.x: put `dags/`, `fipe_pipeline/`, `fleet_intelligence/` and `transform/` where the scheduler can import them, and install `requirements.txt` in the image. Optional Variables:

| Variable | Default | What it does |
|---|---|---|
| `fipe_vehicle_types` | `["carros", "motos", "caminhoes"]` | Vehicle types to extract |
| `fipe_brand_codes` | all brands | Limit the crawl to some brands, per vehicle type: `{"carros": ["21", "23"]}` |
| `fipe_catalog_models` | `false` | `true` crawls only the catalog's FIPE Models (minutes instead of hours) |
| `fleet_seed` | `42` | The synthetic Fleet's seed; changing it generates a new Fleet |
| `fipe_staging_dir` | `/tmp/fipe` | Where the intermediate CSVs go |
| `fleet_warehouse_path` | `/tmp/fipe/fleet_intelligence.duckdb` | The DuckDB warehouse |

A full crawl makes tens of thousands of requests, so for a first run I'd set `fipe_brand_codes` to a few brands.

## LLM evaluations

[![LLM evals](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/PDamaral/Fipe/eval-results/badge.json)](https://github.com/PDamaral/Fipe/blob/eval-results/latest.md)

The tools are tested deterministically on every push. A second tier checks the agent itself (ADR 0006): 20 Fleet Manager questions ([`evals/questions.toml`](evals/questions.toml)), each with the tool the agent must call and the figures its answer must give, taken from the hand-worked golden data. Questions cover Renewal Candidates, cost explanations, benchmarks, simulations, the Renewal Plan, and an Operational Event that must be previewed but never recorded without the Fleet Manager's yes.

- **Runs:** on demand and nightly ([`llm-evals.yml`](.github/workflows/llm-evals.yml)), with an API key that exists only as the `ANTHROPIC_API_KEY` Actions secret. Without it, as on a fork, the run is skipped, not failed. The latest results are published to the [`eval-results`](https://github.com/PDamaral/Fipe/blob/eval-results/latest.md) branch, which feeds the badge.
- **Locally:** copy `.env.example` to `.env` (git-ignored), add a key, and run `python -m evals.run`.
- **Checked on every push, with no key:** each question's expected call is made against the real tools to confirm its answer holds the expected figures, so the answer key can't drift from the data. The agent loop also runs end to end with a scripted LLM.

## What I'd do next

- Only fetch models whose price can have changed instead of the whole table every quarter.
- Data quality checks after the load (row counts per month, prices within a sane range).
