-- Every Vehicle's cost of ownership at each year of life, past and projected (unrounded).
-- Depreciation: drop in FIPE Price between the ages at the start and end of the year.
-- Fixed Costs: IPVA and insurance on the value at the start of the year, plus licensing.
-- Operating costs: the Class Cost Curve scaled by the Vehicle's Cost Factors (ADR 0008),
-- and the per-km ones (fuel, maintenance, tires) by its usage: its own km per month over
-- its class's, when a what-if scenario overrides it (1.0 otherwise).
with years as (
    select
        v.*,
        coalesce(o.km_per_month / v.km_per_month, 1.0) as usage,
        unnest(range(1, g.max_horizon_years + 1)) as year_of_life
    from {{ ref('int_vehicles') }} as v
    cross join {{ ref('stg_global_assumptions') }} as g
    left join {{ ref('stg_vehicle_overrides') }} as o on v.plate = o.plate
    where v.is_evaluable
),

costs as (
    select
        y.plate,
        y.codigo_fipe,
        y.combustivel,
        y.year_of_life,
        y.year_of_life > y.age as is_projected,
        fipe.acquisition_price,
        fipe.value_at_start,
        fipe.value_at_end,
        fipe.value_at_start - fipe.value_at_end as depreciation,
        curve.fuel * f.fuel_factor * y.usage as fuel,
        curve.preventive_maintenance * f.preventive_factor * y.usage as preventive_maintenance,
        curve.corrective_maintenance * f.corrective_factor * y.usage as corrective_maintenance,
        curve.tires * f.tires_factor * y.usage as tires,
        {{ fixed_costs('y.ipva_rate', 'y.insurance_rate', 'y.licensing_cost',
                       'fipe.value_at_start') }} as fixed_costs,
        curve.downtime_days * f.downtime_factor as downtime_days,
        curve.downtime_cost * f.downtime_factor as downtime_cost
    from years as y
    inner join {{ ref('int_class_cost_curve') }} as curve
        on y.vehicle_class = curve.vehicle_class and y.year_of_life = curve.year_of_life
    inner join {{ ref('int_vehicle_cost_factors') }} as f on y.plate = f.plate
    inner join {{ ref('int_fipe_value_by_year') }} as fipe
        on y.codigo_fipe = fipe.codigo_fipe
        and y.combustivel = fipe.combustivel
        and y.year_of_life = fipe.year_of_life
)

select *, {{ operating_and_fixed_costs() }} as operating_and_fixed_costs
from costs
