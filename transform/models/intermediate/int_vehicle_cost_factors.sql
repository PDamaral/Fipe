-- How each Vehicle's costs compare with its Vehicle Class curve, per cost component.
-- 1.0 everywhere until the Vehicle has history.
select
    plate,
    1.0 as fuel_factor,
    1.0 as preventive_factor,
    1.0 as corrective_factor,
    1.0 as tires_factor,
    1.0 as downtime_factor
from {{ ref('int_vehicles') }}
