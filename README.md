# Fipe

Monthly pipeline that pulls vehicle prices from the FIPE table (Brazil's reference price list for used vehicles) and loads them into a SQL database, plus a Power BI dashboard on top. The goal is to support fleet replacement decisions: when a vehicle's market value drops below a threshold, it's a candidate to be replaced.

This started as my capstone for the Data Engineering postgrad at PUC Minas (2023). The first version was generated in the Astro Cloud IDE and didn't actually run outside it. In 2026 I rewrote it so it runs anywhere and is tested.

## How it works

```
FIPE API ──> extract (one task per vehicle type, in parallel) ──> staging CSV ──> load ──> tabela_fipe
                                                                                    └──> Power BI
```

- `fipe_pipeline/client.py`: HTTP client with retries, backoff and a delay between calls (the public API rate-limits).
- `fipe_pipeline/extract.py`: walks brands → models → years, normalizes the response (prices become numbers, snake_case columns) and skips a model if the API fails for it instead of killing the run.
- `fipe_pipeline/load.py`: idempotent load. Rows for the same vehicle type and reference month are replaced, so re-running a month doesn't duplicate data.
- `dags/fipe_dag.py`: Airflow DAG, runs at 03:00 on day 5 of each month. The database comes from the Airflow connection `fipe_db` (Postgres, SQL Server or anything SQLAlchemy supports).
- `dashboard/Dashboard_FIPE.pbix`: the Power BI report.

## Running it

Tests (no network or database needed, the API and the database are faked):

```bash
pip install -r requirements-dev.txt
pytest
```

In Airflow 2.x: put `dags/` and `fipe_pipeline/` in your DAGs folder, install `requirements.txt` in the image and create the `fipe_db` connection. Optional Variables:

| Variable | Default | What it does |
|---|---|---|
| `fipe_vehicle_types` | `["carros", "motos", "caminhoes"]` | Vehicle types to extract |
| `fipe_brand_codes` | all brands | Limit the crawl to some brands |
| `fipe_staging_dir` | `/tmp/fipe` | Where the intermediate CSVs go |

A full crawl makes tens of thousands of requests, so for a first run I'd set `fipe_brand_codes` to a few brands.

## What I'd do next

- Store the raw API responses before normalizing, so the transform can be re-run without calling the API again.
- Only fetch models whose price can have changed instead of the whole table every month.
- Data quality checks after the load (row counts per month, prices within a sane range).
