-- At a Vehicle's Renewal in a given calendar year, transfer each Implement to the new
-- Vehicle or buy a new one? Both compared as Equivalent Annual Costs, with maintenance
-- m(a) = new price x maintenance rate x (1 + growth)^a at Implement age a:
--   buy new:  (new price + sum over k = 1..life of m(k-1) / (1+i)^k) x CRF(i, life)
--   transfer: (resale value forgone + transfer cost
--              + sum over k = 1..remaining life of m(age+k-1) / (1+i)^k) x CRF(i, remaining)
-- where resale value = book value x resale factor (used Implements sell below book).
-- With no useful life left, the Implement can't be transferred: buy new.
-- Capital is what the decision takes at Renewal: the transfer cost, or the new price less
-- the old Implement's resale value.
with renewals as (
    select i.*, k.calendar_year, k.calendar_year - i.installed_year as age
    from {{ ref('int_implements') }} as i
    inner join {{ ref('mart_vehicle_keep_cost') }} as k on i.plate = k.plate
),

new_eac as (
    select
        implement_type,
        (any_value(new_price) + sum(
            new_price * maintenance_rate * pow(1 + maintenance_growth_per_year, k - 1)
            / pow(1 + discount_rate, k)
        ))
        * any_value(discount_rate) * pow(1 + any_value(discount_rate), any_value(useful_life_years))
        / (pow(1 + any_value(discount_rate), any_value(useful_life_years)) - 1)
            as new_equivalent_annual_cost
    from (
        select distinct implement_type, new_price, maintenance_rate, maintenance_growth_per_year,
            discount_rate, useful_life_years,
            unnest(range(1, useful_life_years + 1)) as k
        from {{ ref('int_implements') }}
    )
    group by implement_type
),

transfer_years as (
    select r.*, unnest(range(1, r.useful_life_years - r.age + 1)) as k
    from renewals as r
    where r.useful_life_years - r.age > 0
),

transfer_eac as (
    select
        implement_id,
        calendar_year,
        (
            any_value(new_price * (1 - age / useful_life_years) * resale_factor)
            + any_value(transfer_cost)
            + sum(
                new_price * maintenance_rate * pow(1 + maintenance_growth_per_year, age + k - 1)
                / pow(1 + discount_rate, k)
            )
        )
        * any_value(discount_rate)
        * pow(1 + any_value(discount_rate), any_value(useful_life_years - age))
        / (pow(1 + any_value(discount_rate), any_value(useful_life_years - age)) - 1)
            as transfer_equivalent_annual_cost
    from transfer_years
    group by implement_id, calendar_year
)

select
    r.implement_id,
    r.plate,
    r.calendar_year,
    r.implement_label,
    r.age,
    case
        when t.transfer_equivalent_annual_cost < n.new_equivalent_annual_cost then 'transfer'
        else 'buy new'
    end as decision,
    round(t.transfer_equivalent_annual_cost, 2) as transfer_equivalent_annual_cost,
    round(n.new_equivalent_annual_cost, 2) as new_equivalent_annual_cost,
    round(abs(t.transfer_equivalent_annual_cost - n.new_equivalent_annual_cost), 2) as savings,
    -- Capital at Renewal: the transfer cost, or the new price less the old one's resale.
    round(
        case
            when t.transfer_equivalent_annual_cost < n.new_equivalent_annual_cost
                then r.transfer_cost
            else r.new_price
                - r.new_price * greatest(0, 1 - r.age / r.useful_life_years) * r.resale_factor
        end,
        2
    ) as capital
from renewals as r
inner join new_eac as n on r.implement_type = n.implement_type
left join transfer_eac as t
    on r.implement_id = t.implement_id and r.calendar_year = t.calendar_year
