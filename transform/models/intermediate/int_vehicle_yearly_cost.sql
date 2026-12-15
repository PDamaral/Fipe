-- Every Vehicle's cost of ownership at each year of life, past and projected (unrounded).
-- Depreciation: drop in FIPE Price between the ages at the start and end of the year.
-- Fixed Costs: IPVA and insurance on the value at the start of the year, plus licensing.
-- Operating costs: the Vehicle Class curve scaled by the Vehicle's factors (ADR 0008).
with years as (
    select
        v.*,
        unnest(range(1, g.max_horizon_years + 1)) as year_of_life
    from {{ ref('int_vehicles') }} as v
    cross join {{ ref('stg_global_assumptions') }} as g
    where v.is_evaluable
)

select
    y.plate,
    y.codigo_fipe,
    y.combustivel,
    y.year_of_life,
    y.year_of_life > y.age as is_projected,
    start_value.fipe_price as value_at_start,
    end_value.fipe_price as value_at_end,
    start_value.fipe_price - end_value.fipe_price as depreciation,
    curve.fuel * f.fuel_factor as fuel,
    curve.preventive_maintenance * f.preventive_factor as preventive_maintenance,
    curve.corrective_maintenance * f.corrective_factor as corrective_maintenance,
    curve.tires * f.tires_factor as tires,
    (y.ipva_rate + y.insurance_rate) * start_value.fipe_price + y.licensing_cost as fixed_costs,
    curve.downtime_cost * f.downtime_factor as downtime_cost
from years as y
inner join {{ ref('int_class_cost_curve') }} as curve
    on y.vehicle_class = curve.vehicle_class and y.year_of_life = curve.year_of_life
inner join {{ ref('int_vehicle_cost_factors') }} as f on y.plate = f.plate
inner join {{ ref('int_fipe_age_curve') }} as start_value
    on y.codigo_fipe = start_value.codigo_fipe
    and y.combustivel = start_value.combustivel
    and start_value.age = y.year_of_life - 1
inner join {{ ref('int_fipe_age_curve') }} as end_value
    on y.codigo_fipe = end_value.codigo_fipe
    and y.combustivel = end_value.combustivel
    and end_value.age = y.year_of_life
