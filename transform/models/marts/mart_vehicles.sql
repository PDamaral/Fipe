-- Each Vehicle with its FIPE Model, age, Economic Life and how its costs compare with its
-- Vehicle Class.
with economic_life as (
    select
        plate,
        arg_min(years_kept, equivalent_annual_cost) as economic_life_years,
        min(equivalent_annual_cost) as economic_life_equivalent_annual_cost
    from {{ ref('mart_vehicle_equivalent_annual_cost') }}
    group by plate
)

select
    v.plate,
    v.vehicle_class,
    v.vehicle_class_label,
    v.codigo_fipe,
    v.marca,
    v.modelo,
    v.ano_modelo,
    v.combustivel,
    v.age,
    v.snapshot_date as fipe_snapshot_date,
    v.is_evaluable,
    v.not_evaluable_reason,
    e.economic_life_years,
    e.economic_life_equivalent_annual_cost,
    round(f.fuel_factor, 2) as fuel_factor,
    round(f.preventive_factor, 2) as preventive_factor,
    round(f.corrective_factor, 2) as corrective_factor,
    round(f.tires_factor, 2) as tires_factor,
    round(f.downtime_factor, 2) as downtime_factor
from {{ ref('int_vehicles') }} as v
inner join {{ ref('int_vehicle_cost_factors') }} as f on v.plate = f.plate
left join economic_life as e on v.plate = e.plate
