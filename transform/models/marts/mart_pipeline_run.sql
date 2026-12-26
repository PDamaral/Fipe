-- The Pipeline Run every answer is based on: the latest build that succeeded. A view, so
-- it reads the run log at question time (the build marks a run succeeded after dbt ends).
{{ config(materialized='view') }}
select
    run_id,
    started_at,
    finished_at,
    fleet,
    seed,
    fleet_generated,
    assumptions_hash,
    fipe_snapshot_date
from {{ source('raw', 'pipeline_runs') }}
where status = 'succeeded'
order by finished_at desc, run_id
limit 1
