-- Each Vehicle's mileage, kept current by odometer readings (story 30): its latest
-- odometer and when it was read, and the kilometers of its last 12 months with data.
with latest_reading as (
    select plate, arg_max(odometer_km, read_on) as odometer_km, max(read_on) as read_on
    from {{ ref('int_odometer_readings') }}
    group by plate
),

latest_month as (
    select plate, max(month_start) as month_start
    from {{ ref('int_vehicle_monthly_km') }}
    group by plate
),

last_12_months as (
    select k.plate, sum(k.km) as km_last_12_months
    from {{ ref('int_vehicle_monthly_km') }} as k
    inner join latest_month as l on k.plate = l.plate
    where k.month_start > l.month_start - interval 12 month
    group by k.plate
)

select
    v.plate,
    r.odometer_km,
    r.read_on,
    round(m.km_last_12_months, 1) as km_last_12_months
from {{ ref('stg_fleet_vehicles') }} as v
left join latest_reading as r on v.plate = r.plate
left join last_12_months as m on v.plate = m.plate
where r.plate is not null or m.plate is not null
