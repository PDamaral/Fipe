-- Implement costs, tracked apart from their Vehicle's: straight-line book value over the
-- Implement's useful life, and this year's maintenance.
with snapshot as (
    select distinct snapshot_year from {{ ref('int_fipe_age_curve') }}
),

aged as (
    select i.*, s.snapshot_year - i.installed_year as age
    from {{ ref('int_implements') }} as i
    cross join snapshot as s
)

select
    implement_id,
    plate,
    implement_type,
    implement_label,
    installed_year,
    age,
    round({{ implement_book_value('new_price', 'age', 'useful_life_years') }}, 2) as book_value,
    round({{ implement_maintenance('new_price', 'maintenance_rate',
                                   'maintenance_growth_per_year', 'age') }}, 2)
        as maintenance_this_year
from aged
