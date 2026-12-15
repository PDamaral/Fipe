-- Owning a Vehicle always costs something: a zero or negative EAC means broken inputs.
select *
from {{ ref('mart_vehicle_equivalent_annual_cost') }}
where equivalent_annual_cost <= 0
