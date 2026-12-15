-- Cost of ownership per Vehicle per year of life, in R$ (rounded to cents).
select
    plate,
    year_of_life,
    round(depreciation, 2) as depreciation,
    round(fixed_costs, 2) as fixed_costs,
    round(depreciation + fixed_costs, 2) as total_cost
from {{ ref('int_vehicle_yearly_cost') }}
