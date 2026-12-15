select implement_id, plate, implement_type, cast(installed_year as integer) as installed_year
from {{ source('raw', 'fleet_implements') }}
