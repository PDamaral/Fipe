-- Every Vehicle older than a year must have one cost row per year of life; a gap means its
-- FIPE Model is missing a price at some age in the latest FIPE Snapshot.
select v.plate, v.age, count(c.year_of_life) as cost_rows
from {{ ref('mart_vehicles') }} as v
left join {{ ref('mart_vehicle_yearly_cost') }} as c on v.plate = c.plate
group by v.plate, v.age
having count(c.year_of_life) <> v.age
