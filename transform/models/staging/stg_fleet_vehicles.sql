select
    plate,
    vehicle_class,
    codigo_fipe,
    combustivel,
    cast(ano_modelo as integer) as ano_modelo
from {{ source('raw', 'fleet_vehicles') }}
