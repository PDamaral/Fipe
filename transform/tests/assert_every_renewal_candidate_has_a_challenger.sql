-- Every evaluable Vehicle has a Challenger, so every Renewal Candidate does too.
select v.plate
from {{ ref('mart_vehicles') }} as v
left join {{ ref('mart_challengers') }} as c
    on v.vehicle_class = c.vehicle_class
    and v.codigo_fipe = c.codigo_fipe
    and v.combustivel = c.combustivel
where v.is_evaluable and c.codigo_fipe is null
