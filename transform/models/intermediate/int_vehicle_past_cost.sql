-- Each Vehicle's cost in every year of life it has completed (no projected years), with its
-- Vehicle Class: what peer benchmarks compare.
select
    y.plate,
    v.vehicle_class,
    y.year_of_life,
    y.depreciation,
    y.fuel,
    y.preventive_maintenance,
    y.corrective_maintenance,
    y.tires,
    y.fixed_costs,
    y.downtime_cost,
    y.depreciation + y.operating_and_fixed_costs as total_cost
from {{ ref('int_vehicle_yearly_cost') }} as y
inner join {{ ref('int_vehicles') }} as v on y.plate = v.plate
where not y.is_projected
