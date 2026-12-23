-- The Renewal Plan without a capital cap, starting the year after the FIPE Snapshot
-- (ADR 0009): each Defender is renewed in the first year it is a Renewal Candidate, within
-- the planning horizon. A cap is applied at question time, by the rule in ADR 0009.
with snapshot as (
    select distinct snapshot_year from {{ ref('int_fipe_age_curve') }}
),

first_candidate_year as (
    select k.plate, min(k.calendar_year) as renewal_year
    from {{ ref('mart_vehicle_keep_cost') }} as k
    cross join snapshot as s
    where k.savings_from_renewing > 0
        and k.calendar_year between s.snapshot_year + 1
            and s.snapshot_year + {{ var('plan_horizon_years') }}
    group by k.plate
)

select
    f.plate,
    f.renewal_year,
    k.savings_from_renewing,
    r.renewal_capital
from first_candidate_year as f
inner join {{ ref('mart_vehicle_keep_cost') }} as k
    on f.plate = k.plate and f.renewal_year = k.calendar_year
inner join (
    select plate, calendar_year, capital as renewal_capital
    from {{ ref('mart_renewal_capital') }}
) as r
    on f.plate = r.plate and f.renewal_year = r.calendar_year
