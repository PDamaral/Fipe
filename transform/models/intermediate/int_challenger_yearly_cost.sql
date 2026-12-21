-- The Challenger of a Defender is a 0 km Vehicle of the same FIPE Model and Vehicle Class:
-- like-for-like Renewal. A Challenger has no history, so it follows its Class Cost Curve
-- exactly (every Cost Factor 1.0). One row per Challenger per year of life it can be priced.
with challengers as (
    select distinct
        v.vehicle_class, v.codigo_fipe, v.combustivel, v.ipva_rate, v.insurance_rate,
        v.licensing_cost
    from {{ ref('int_vehicles') }} as v
    where v.is_evaluable
),

costs as (
    select
        c.vehicle_class,
        c.codigo_fipe,
        c.combustivel,
        fipe.year_of_life,
        fipe.acquisition_price,
        fipe.value_at_end,
        curve.fuel,
        curve.preventive_maintenance,
        curve.corrective_maintenance,
        curve.tires,
        {{ fixed_costs('c.ipva_rate', 'c.insurance_rate', 'c.licensing_cost',
                       'fipe.value_at_start') }} as fixed_costs,
        curve.downtime_cost
    from challengers as c
    inner join {{ ref('int_fipe_value_by_year') }} as fipe
        on c.codigo_fipe = fipe.codigo_fipe and c.combustivel = fipe.combustivel
    inner join {{ ref('int_class_cost_curve') }} as curve
        on c.vehicle_class = curve.vehicle_class and fipe.year_of_life = curve.year_of_life
)

select
    vehicle_class,
    codigo_fipe,
    combustivel,
    year_of_life,
    value_at_end,
    acquisition_price,
    g.discount_rate,
    {{ operating_and_fixed_costs() }} as operating_and_fixed_costs
from costs
cross join {{ ref('stg_global_assumptions') }} as g
