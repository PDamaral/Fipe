-- Capital a Renewal takes at the start of each calendar year a Defender can be priced:
-- the Challenger's 0 km price, less the Defender's resale (its FIPE Price at that age), plus
-- what each of its Implements takes (transfer cost, or new price less the old one's resale).
with implements as (
    select plate, calendar_year, sum(capital) as implements_capital
    from {{ ref('mart_implement_renewal') }}
    group by plate, calendar_year
)

select
    k.plate,
    k.calendar_year,
    c.zero_km_price as challenger_price,
    round(y.value_at_start, 2) as defender_resale_value,
    coalesce(i.implements_capital, 0) as implements_capital,
    round(c.zero_km_price - y.value_at_start + coalesce(i.implements_capital, 0), 2) as capital
from {{ ref('mart_vehicle_keep_cost') }} as k
inner join {{ ref('int_vehicles') }} as v on k.plate = v.plate
inner join {{ ref('int_vehicle_yearly_cost') }} as y
    on k.plate = y.plate and k.year_of_life = y.year_of_life
inner join {{ ref('mart_challengers') }} as c
    on v.vehicle_class = c.vehicle_class
    and v.codigo_fipe = c.codigo_fipe
    and v.combustivel = c.combustivel
left join implements as i on k.plate = i.plate and k.calendar_year = i.calendar_year
