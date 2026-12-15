select
    implement_type,
    label as implement_label,
    new_price,
    cast(useful_life_years as integer) as useful_life_years,
    maintenance_rate,
    maintenance_growth_per_year,
    transfer_cost,
    resale_factor
from {{ source('raw', 'implement_assumptions') }}
