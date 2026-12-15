-- Every evaluable Vehicle must have a cost row for each year of life it has completed.
select v.plate, v.age, count(c.year_of_life) as past_cost_rows
from {{ ref('mart_vehicles') }} as v
left join {{ ref('mart_vehicle_yearly_cost') }} as c
    on v.plate = c.plate and not c.is_projected
where v.is_evaluable
group by v.plate, v.age
having count(c.year_of_life) <> v.age
