-- Kilometers each Vehicle ran each month: what its history reports, or else the odometer
-- gained over the month (its highest reading that month less the last one before it).
with reported as (
    select plate, cast(month || '-01' as date) as month_start, sum(km) as km
    from {{ source('raw', 'vehicle_monthly_history') }}
    where km is not null
    group by plate, cast(month || '-01' as date)
),

read_months as (
    select plate, date_trunc('month', read_on) as month_start, max(odometer_km) as odometer_km
    from {{ ref('int_odometer_readings') }}
    group by plate, date_trunc('month', read_on)
),

from_odometer as (
    select
        m.plate,
        m.month_start,
        m.odometer_km - (
            select max(r.odometer_km) from {{ ref('int_odometer_readings') }} as r
            where r.plate = m.plate and r.read_on < m.month_start
        ) as km
    from read_months as m
    where not exists (
        select 1 from reported as h
        where h.plate = m.plate and h.month_start = m.month_start
    )
)

select plate, month_start, km, 'history' as source from reported
union all
select plate, month_start, km, 'odometer' as source from from_odometer where km is not null
