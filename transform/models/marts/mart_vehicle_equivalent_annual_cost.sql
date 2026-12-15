-- Equivalent Annual Cost of keeping each Vehicle for n years (ADR 0003). Acquisition price
-- is the 0 km FIPE Price (the Vehicle was bought new).
with yearly as (
    select
        y.plate,
        y.year_of_life,
        y.value_at_end,
        y.fuel + y.preventive_maintenance + y.corrective_maintenance + y.tires
            + y.fixed_costs + y.downtime_cost as operating_and_fixed_costs,
        g.discount_rate,
        acquisition.fipe_price as acquisition_price
    from {{ ref('int_vehicle_yearly_cost') }} as y
    cross join {{ ref('stg_global_assumptions') }} as g
    inner join {{ ref('int_fipe_age_curve') }} as acquisition
        on y.codigo_fipe = acquisition.codigo_fipe
        and y.combustivel = acquisition.combustivel
        and acquisition.age = 0
),

eac as (
    {{ equivalent_annual_cost('yearly', 'plate') }}
)

select * from eac
