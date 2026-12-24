-- Every odometer reading of a Vehicle: the generated history's month-end odometer, and the
-- odometer of each Operational Event in effect (readings and refuellings).
select
    plate,
    last_day(cast(month || '-01' as date)) as read_on,
    odometer_km,
    'history' as source
from {{ source('raw', 'vehicle_monthly_history') }}
where odometer_km is not null

union all

select
    e.plate,
    e.date as read_on,
    e.odometer_km,
    'operational_event' as source
from {{ source('raw', 'operational_events') }} as e
where e.odometer_km is not null
    and not exists (
        select 1 from {{ source('raw', 'operational_events') }} as c
        where c.corrects_event_id = e.event_id
    )
