-- Cost of ownership per Vehicle per year of life, past and projected, in R$ (cents).
select
    plate,
    year_of_life,
    is_projected,
    round(depreciation, 2) as depreciation,
    round(fuel, 2) as fuel,
    round(preventive_maintenance, 2) as preventive_maintenance,
    round(corrective_maintenance, 2) as corrective_maintenance,
    round(tires, 2) as tires,
    round(fixed_costs, 2) as fixed_costs,
    round(downtime_cost, 2) as downtime_cost,
    round(
        depreciation + fuel + preventive_maintenance + corrective_maintenance + tires
        + fixed_costs + downtime_cost,
        2
    ) as total_cost
from {{ ref('int_vehicle_yearly_cost') }}
