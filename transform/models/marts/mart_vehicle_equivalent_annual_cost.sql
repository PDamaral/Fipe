-- Equivalent Annual Cost of keeping each Vehicle for n years (ADR 0003). Acquisition price
-- is the 0 km FIPE Price (the Vehicle was bought new).
with yearly as (
    select
        y.plate,
        y.year_of_life,
        y.value_at_end,
        y.operating_and_fixed_costs,
        g.discount_rate,
        y.acquisition_price
    from {{ ref('int_vehicle_yearly_cost') }} as y
    cross join {{ ref('stg_global_assumptions') }} as g
),

eac as (
    {{ equivalent_annual_cost('yearly', 'plate') }}
)

select * from eac
