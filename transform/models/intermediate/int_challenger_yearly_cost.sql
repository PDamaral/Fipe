-- The Challenger of a Defender is a 0 km Vehicle of the same FIPE Model and Vehicle Class:
-- like-for-like Renewal. A new Vehicle has no history, so it follows its Class Cost Curve
-- exactly (every Cost Factor 1.0). One row per Challenger per year of life it can be priced.
with challengers as (
    select distinct
        v.vehicle_class, v.codigo_fipe, v.combustivel, v.ipva_rate, v.insurance_rate,
        v.licensing_cost
    from {{ ref('int_vehicles') }} as v
    where v.is_evaluable
),

years as (
    select c.*, unnest(range(1, g.max_horizon_years + 1)) as year_of_life
    from challengers as c
    cross join {{ ref('stg_global_assumptions') }} as g
)

select
    y.vehicle_class,
    y.codigo_fipe,
    y.combustivel,
    y.year_of_life,
    end_value.fipe_price as value_at_end,
    acquisition.fipe_price as acquisition_price,
    g.discount_rate,
    curve.fuel + curve.preventive_maintenance + curve.corrective_maintenance + curve.tires
        + curve.downtime_cost
        + (y.ipva_rate + y.insurance_rate) * start_value.fipe_price + y.licensing_cost
        as operating_and_fixed_costs
from years as y
cross join {{ ref('stg_global_assumptions') }} as g
inner join {{ ref('int_class_cost_curve') }} as curve
    on y.vehicle_class = curve.vehicle_class and y.year_of_life = curve.year_of_life
inner join {{ ref('int_fipe_age_curve') }} as acquisition
    on y.codigo_fipe = acquisition.codigo_fipe
    and y.combustivel = acquisition.combustivel
    and acquisition.age = 0
inner join {{ ref('int_fipe_age_curve') }} as start_value
    on y.codigo_fipe = start_value.codigo_fipe
    and y.combustivel = start_value.combustivel
    and start_value.age = y.year_of_life - 1
inner join {{ ref('int_fipe_age_curve') }} as end_value
    on y.codigo_fipe = end_value.codigo_fipe
    and y.combustivel = end_value.combustivel
    and end_value.age = y.year_of_life
