select
    discount_rate,
    cast(max_horizon_years as integer) as max_horizon_years
from {{ source('raw', 'global_assumptions') }}
