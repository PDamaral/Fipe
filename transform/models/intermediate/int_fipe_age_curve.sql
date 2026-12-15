-- FIPE Price by age for each FIPE Model, read from the latest FIPE Snapshot (ADR 0007).
-- Age 0 is the 0 km price; age n is the model year n years before the snapshot year.
-- Model years at or after the snapshot year (FIPE lists next year's models early) are
-- not an age and are left out.
with latest as (
    select max(snapshot_date) as snapshot_date
    from {{ ref('stg_fipe_prices') }}
),

prices as (
    select
        p.*,
        cast(substr(p.snapshot_date, 1, 4) as integer) as snapshot_year
    from {{ ref('stg_fipe_prices') }} as p
    inner join latest on p.snapshot_date = latest.snapshot_date
)

select
    snapshot_date,
    snapshot_year,
    codigo_fipe,
    combustivel,
    marca,
    modelo,
    case when is_zero_km then 0 else snapshot_year - ano_modelo end as age,
    fipe_price
from prices
where is_zero_km or snapshot_year - ano_modelo >= 1
