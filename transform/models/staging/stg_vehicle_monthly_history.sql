-- One row per Vehicle per month of operating history.
select
    plate,
    month,
    cast(substr(month, 1, 4) as integer) as calendar_year,
    km,
    fuel_liters,
    fuel_cost,
    preventive_cost,
    corrective_cost,
    tire_cost,
    downtime_days
from {{ source('raw', 'vehicle_monthly_history') }}
