-- Each Challenger's Economic Life and lowest Equivalent Annual Cost: what a 0 km Vehicle of
-- that FIPE Model and Vehicle Class costs per year, at best.
with yearly as (
    select
        vehicle_class || '|' || codigo_fipe || '|' || combustivel as challenger_key,
        *
    from {{ ref('int_challenger_yearly_cost') }}
),

eac as (
    {{ equivalent_annual_cost('yearly', 'challenger_key') }}
),

models as (
    select distinct
        y.challenger_key, y.vehicle_class, y.codigo_fipe, y.combustivel,
        a.modelo, y.acquisition_price
    from yearly as y
    inner join {{ ref('int_fipe_age_curve') }} as a
        on y.codigo_fipe = a.codigo_fipe and y.combustivel = a.combustivel and a.age = 0
)

select
    m.vehicle_class,
    m.codigo_fipe,
    m.combustivel,
    m.modelo,
    m.acquisition_price as zero_km_price,
    arg_min(e.years_kept, e.equivalent_annual_cost) as economic_life_years,
    min(e.equivalent_annual_cost) as equivalent_annual_cost
from eac as e
inner join models as m on e.challenger_key = m.challenger_key
group by all
