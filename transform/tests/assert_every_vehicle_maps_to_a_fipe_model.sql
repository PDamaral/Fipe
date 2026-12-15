-- A Vehicle whose FIPE Model is not in the latest FIPE Snapshot silently drops out of every
-- mart: fail instead.
select f.plate, f.codigo_fipe, f.combustivel
from {{ ref('stg_fleet_vehicles') }} as f
left join {{ ref('mart_vehicles') }} as v on f.plate = v.plate
where v.plate is null
