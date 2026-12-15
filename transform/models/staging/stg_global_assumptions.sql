select discount_rate
from {{ source('raw', 'global_assumptions') }}
