-- The Pipeline Run every answer is based on: the latest build that succeeded. A view, so
-- it reads the run log at question time (the build marks a run succeeded after dbt ends).
{{ config(materialized='view') }}
select
    runs.run_id,
    started_at,
    finished_at,
    fleet,
    seed,
    fleet_generated,
    assumptions_hash,
    runs.fipe_snapshot_date,
    snapshots.scope is null as fipe_snapshot_full,
    snapshots.scope as fipe_snapshot_scope
from {{ source('raw', 'pipeline_runs') }} as runs
left join {{ source('raw', 'fipe_snapshots') }} as snapshots
    on snapshots.snapshot_date = runs.fipe_snapshot_date
where runs.status = 'succeeded'
order by runs.finished_at desc, runs.run_id
limit 1
