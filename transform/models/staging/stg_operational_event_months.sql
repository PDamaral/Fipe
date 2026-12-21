-- Operational Events still in effect (not replaced by a later correction), as months of
-- operating history. A month only reports the cost components its events cover; the others
-- stay null, so a month with only Corrective Maintenance doesn't read as a month with no fuel.
with in_effect as (
    select e.*
    from {{ source('raw', 'operational_events') }} as e
    where not exists (
        select 1 from {{ source('raw', 'operational_events') }} as c
        where c.corrects_event_id = e.event_id
    )
)

select
    plate,
    strftime(date, '%Y-%m') as month,
    cast(null as double) as km,
    sum(case when type = 'refuelling' then liters end) as fuel_liters,
    sum(case when type = 'refuelling' then cost end) as fuel_cost,
    sum(case when type = 'maintenance' and kind = 'preventive' then cost end) as preventive_cost,
    sum(case when type = 'maintenance' and kind = 'corrective' then cost end) as corrective_cost,
    cast(null as double) as tire_cost,
    sum(case when type = 'maintenance' then downtime_days end) as downtime_days
from in_effect
group by plate, strftime(date, '%Y-%m')
