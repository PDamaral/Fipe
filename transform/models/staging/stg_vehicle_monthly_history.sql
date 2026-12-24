-- One row per Vehicle per month per source: the generated history and the Operational
-- Events the Fleet Manager recorded. Null means the month doesn't report that component.
with history as (
    select
        plate, month, km, fuel_liters, fuel_cost, preventive_cost, corrective_cost,
        tire_cost, downtime_days, odometer_km, 'history' as source
    from {{ source('raw', 'vehicle_monthly_history') }}

    union all

    select
        plate, month, km, fuel_liters, fuel_cost, preventive_cost, corrective_cost,
        tire_cost, downtime_days, cast(null as double) as odometer_km,
        'operational_event' as source
    from {{ ref('stg_operational_event_months') }}
)

select *, cast(substr(month, 1, 4) as integer) as calendar_year
from history
