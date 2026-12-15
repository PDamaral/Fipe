select plate
from {{ ref('mart_vehicles') }}
where is_evaluable and economic_life_years is null
