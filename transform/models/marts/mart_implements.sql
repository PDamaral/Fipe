-- Implement costs, tracked apart from their Vehicle's: straight-line book value over the
-- useful life, and this year's maintenance (a share of the new price, growing with age).
with snapshot as (
    select distinct snapshot_year from {{ ref('int_fipe_age_curve') }}
)

select
    i.implement_id,
    i.plate,
    i.implement_type,
    i.implement_label,
    i.installed_year,
    s.snapshot_year - i.installed_year as age,
    round(i.new_price * greatest(0, 1 - (s.snapshot_year - i.installed_year)
        / i.useful_life_years), 2) as book_value,
    round(i.new_price * i.maintenance_rate
        * pow(1 + i.maintenance_growth_per_year, s.snapshot_year - i.installed_year), 2)
        as maintenance_this_year
from {{ ref('int_implements') }} as i
cross join snapshot as s
