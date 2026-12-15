-- Each Vehicle with its age at the latest FIPE Snapshot and its Vehicle Class assumptions.
with snapshot as (
    select distinct snapshot_date, snapshot_year
    from {{ ref('int_fipe_age_curve') }}
),

fipe_models as (
    select codigo_fipe, combustivel, any_value(marca) as marca, any_value(modelo) as modelo
    from {{ ref('int_fipe_age_curve') }}
    group by codigo_fipe, combustivel
)

select
    v.plate,
    v.vehicle_class,
    c.vehicle_class_label,
    v.codigo_fipe,
    m.marca,
    m.modelo,
    v.ano_modelo,
    v.combustivel,
    s.snapshot_date,
    s.snapshot_year - v.ano_modelo as age,
    c.ipva_rate,
    c.insurance_rate,
    c.licensing_cost
from {{ ref('stg_fleet_vehicles') }} as v
cross join snapshot as s
inner join {{ ref('stg_class_assumptions') }} as c on v.vehicle_class = c.vehicle_class
inner join fipe_models as m
    on v.codigo_fipe = m.codigo_fipe and v.combustivel = m.combustivel
