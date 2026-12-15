select
    plate,
    vehicle_class,
    vehicle_class_label,
    codigo_fipe,
    marca,
    modelo,
    ano_modelo,
    combustivel,
    age,
    snapshot_date as fipe_snapshot_date
from {{ ref('int_vehicles') }}
