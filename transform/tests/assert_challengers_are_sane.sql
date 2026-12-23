-- A Challenger costs something every year, and its Economic Life falls within the horizon.
select c.*
from {{ ref('mart_challengers') }} as c
cross join {{ ref('stg_global_assumptions') }} as g
where c.equivalent_annual_cost <= 0
    or c.zero_km_price <= 0
    or c.economic_life_years < 1
    or c.economic_life_years > g.max_horizon_years
