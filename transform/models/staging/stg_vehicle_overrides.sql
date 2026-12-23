select plate, km_per_month
from {{ source('raw', 'vehicle_overrides') }}
