-- Fails if a Vehicle has more than one cost row for the same year of life.
select plate, year_of_life, count(*) as rows_for_year
from {{ ref('mart_vehicle_yearly_cost') }}
group by plate, year_of_life
having count(*) > 1
