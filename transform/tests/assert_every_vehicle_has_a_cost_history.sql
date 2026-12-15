-- Every Vehicle must have a cost row for each year of life it has completed; a gap means
-- its FIPE Model has no price at some age in the latest FIPE Snapshot.
select v.plate, v.age, count(c.year_of_life) as past_cost_rows
from {{ ref('mart_vehicles') }} as v
left join {{ ref('mart_vehicle_yearly_cost') }} as c
    on v.plate = c.plate and not c.is_projected
group by v.plate, v.age
having count(c.year_of_life) <> v.age
