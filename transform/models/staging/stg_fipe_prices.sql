-- FIPE Prices of complete FIPE Snapshots only.
select
    p.snapshot_date,
    p.tipo_veiculo,
    p.codigo_fipe,
    p.marca,
    p.modelo,
    p.ano_modelo,
    p.is_zero_km,
    p.combustivel,
    p.valor as fipe_price
from {{ source('raw', 'fipe_prices') }} as p
inner join {{ source('raw', 'fipe_snapshots') }} as s
    on p.snapshot_date = s.snapshot_date
