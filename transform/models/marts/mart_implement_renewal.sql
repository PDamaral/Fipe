-- At a Vehicle's Renewal in a given calendar year, transfer each Implement to the Challenger
-- or buy a new one? Both compared as Equivalent Annual Costs, with m(a) the Implement's
-- maintenance in a year it starts at age a:
--   buy new:  (new price + sum over y = 1..life of m(y-1) / (1+i)^y) x CRF(i, life)
--   transfer: (resale value forgone + transfer cost
--              + sum over y = 1..remaining life of m(age+y-1) / (1+i)^y) x CRF(i, remaining)
-- where resale value = book value x resale factor (used Implements sell below book).
-- With no useful life left, the Implement can't be transferred: buy new.
-- Capital is what the decision takes at Renewal: the transfer cost, or the new price less
-- the old Implement's resale value.
with renewals as (
    select i.*, keep.calendar_year, keep.calendar_year - i.installed_year as age
    from {{ ref('int_implements') }} as i
    inner join {{ ref('mart_vehicle_keep_cost') }} as keep on i.plate = keep.plate
),

new_eac as (
    select
        implement_type,
        (any_value(new_price) + sum(
            {{ implement_maintenance('new_price', 'maintenance_rate',
                                     'maintenance_growth_per_year', 'year_of_use - 1') }}
            / pow(1 + discount_rate, year_of_use)
        ))
        * {{ capital_recovery_factor('any_value(discount_rate)',
                                     'any_value(useful_life_years)') }}
            as new_equivalent_annual_cost
    from (
        select distinct implement_type, new_price, maintenance_rate, maintenance_growth_per_year,
            discount_rate, useful_life_years,
            unnest(range(1, useful_life_years + 1)) as year_of_use
        from {{ ref('int_implements') }}
    )
    group by implement_type
),

transfer_years as (
    select r.*, unnest(range(1, r.useful_life_years - r.age + 1)) as year_of_use
    from renewals as r
    where r.useful_life_years - r.age > 0
),

transfer_eac as (
    select
        implement_id,
        calendar_year,
        (
            any_value({{ implement_resale_value('new_price', 'age', 'useful_life_years',
                                                'resale_factor') }})
            + any_value(transfer_cost)
            + sum(
                {{ implement_maintenance('new_price', 'maintenance_rate',
                                         'maintenance_growth_per_year',
                                         'age + year_of_use - 1') }}
                / pow(1 + discount_rate, year_of_use)
            )
        )
        * {{ capital_recovery_factor('any_value(discount_rate)',
                                     'any_value(useful_life_years - age)') }}
            as transfer_equivalent_annual_cost
    from transfer_years
    group by implement_id, calendar_year
),

decided as (
    select
        r.*,
        t.transfer_equivalent_annual_cost,
        n.new_equivalent_annual_cost,
        coalesce(t.transfer_equivalent_annual_cost < n.new_equivalent_annual_cost, false)
            as transfers
    from renewals as r
    inner join new_eac as n on r.implement_type = n.implement_type
    left join transfer_eac as t
        on r.implement_id = t.implement_id and r.calendar_year = t.calendar_year
)

select
    implement_id,
    plate,
    calendar_year,
    implement_label,
    age,
    case when transfers then 'transfer' else 'buy new' end as decision,
    round(transfer_equivalent_annual_cost, 2) as transfer_equivalent_annual_cost,
    round(new_equivalent_annual_cost, 2) as new_equivalent_annual_cost,
    round(abs(transfer_equivalent_annual_cost - new_equivalent_annual_cost), 2) as savings,
    round(
        case
            when transfers then transfer_cost
            else new_price
                - {{ implement_resale_value('new_price', 'age', 'useful_life_years',
                                            'resale_factor') }}
        end,
        2
    ) as capital
from decided
