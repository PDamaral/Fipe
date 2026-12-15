-- Economic Life must fall between 1 and the planning horizon.
select v.plate, v.economic_life_years, g.max_horizon_years
from {{ ref('mart_vehicles') }} as v
cross join {{ ref('stg_global_assumptions') }} as g
where v.economic_life_years < 1 or v.economic_life_years > g.max_horizon_years
