-- Renewal Capital per year of the plan without a cap, every year of the horizon listed
-- (a year with no Renewals takes 0).
with snapshot as (
    select distinct snapshot_year from {{ ref('int_fipe_age_curve') }}
),

years as (
    select unnest(range(s.snapshot_year + 1, s.snapshot_year + {{ var('plan_horizon_years') }} + 1))
        as plan_year
    from snapshot as s
)

select
    y.plan_year,
    count(p.plate) as renewals,
    round(coalesce(sum(p.renewal_capital), 0), 2) as total_renewal_capital
from years as y
left join {{ ref('mart_renewal_plan') }} as p on y.plan_year = p.renewal_year
group by y.plan_year
