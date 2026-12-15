-- Each Vehicle with its age at the latest FIPE Snapshot, its Vehicle Class assumptions, the
-- price of the fuel it uses, and whether its costs can be evaluated at all. A Vehicle is
-- not evaluable when its FIPE Model is missing from the snapshot, has no 0 km price (no
-- acquisition price and no Challenger), or lacks a price at some age up to its own.
with snapshot as (
    select distinct snapshot_date, snapshot_year
    from {{ ref('int_fipe_age_curve') }}
),

latest_prices as (
    select p.codigo_fipe, p.combustivel, any_value(p.marca) as marca, any_value(p.modelo) as modelo
    from {{ ref('stg_fipe_prices') }} as p
    inner join snapshot as s on p.snapshot_date = s.snapshot_date
    group by p.codigo_fipe, p.combustivel
),

curves as (
    select codigo_fipe, combustivel, max(age) as max_priced_age
    from {{ ref('int_fipe_age_curve') }}
    group by codigo_fipe, combustivel
),

vehicles as (
    select
        v.plate,
        v.codigo_fipe,
        m.marca,
        m.modelo,
        v.ano_modelo,
        v.combustivel,
        s.snapshot_date,
        s.snapshot_year - v.ano_modelo as age,
        f.fuel_price,
        case
            when m.codigo_fipe is null then 'Its FIPE Model is not in the latest FIPE Snapshot.'
            when cv.codigo_fipe is null
                then 'FIPE has no 0 km price for its FIPE Model, so there is no Challenger.'
            when cv.max_priced_age < s.snapshot_year - v.ano_modelo
                then 'FIPE has no price for its FIPE Model at some age up to its own.'
        end as not_evaluable_reason,
        c.*
    from {{ ref('stg_fleet_vehicles') }} as v
    cross join snapshot as s
    inner join {{ ref('stg_class_assumptions') }} as c on v.vehicle_class = c.vehicle_class
    inner join {{ ref('stg_fuel_prices') }} as f on c.fuel = f.fuel
    left join latest_prices as m
        on v.codigo_fipe = m.codigo_fipe and v.combustivel = m.combustivel
    left join curves as cv
        on v.codigo_fipe = cv.codigo_fipe and v.combustivel = cv.combustivel
)

select *, not_evaluable_reason is null as is_evaluable
from vehicles
