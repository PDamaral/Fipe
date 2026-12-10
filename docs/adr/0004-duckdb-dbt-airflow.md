# DuckDB + dbt, orchestrated by Airflow

The project has to run end to end on a reviewer's laptop with no cloud account, while still showing layered modeling and data tests. We store everything in a single DuckDB file, model it with dbt (staging → intermediate → marts, with dbt tests on the marts the agent reads) and keep Airflow, already used for the FIPE load, as the orchestrator.

## Considered Options

- **Postgres + dbt in Docker**: closer to production, but a heavier setup for anyone cloning the repo, with no modeling benefit at this data size.
- **BigQuery or Snowflake**: what most companies run, but nobody can reproduce the project without credentials. Moving to one later is a dbt adapter change, documented as the production path.
