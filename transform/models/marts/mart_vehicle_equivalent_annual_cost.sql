-- Equivalent Annual Cost of keeping each Vehicle for n years (ADR 0003):
--   EAC(n) = (acquisition price - FIPE Price at age n / (1+i)^n + sum of yearly costs / (1+i)^t)
--            * i (1+i)^n / ((1+i)^n - 1)
-- Yearly costs here exclude Depreciation, which the acquisition and resale terms carry.
-- Acquisition price is the 0 km FIPE Price (the Vehicle was bought new).
with yearly as (
    select
        y.plate,
        y.year_of_life,
        y.value_at_end,
        y.fuel + y.preventive_maintenance + y.corrective_maintenance + y.tires
            + y.fixed_costs + y.downtime_cost as operating_and_fixed_costs,
        g.discount_rate,
        acquisition.fipe_price as acquisition_price
    from {{ ref('int_vehicle_yearly_cost') }} as y
    cross join {{ ref('stg_global_assumptions') }} as g
    inner join {{ ref('int_fipe_age_curve') }} as acquisition
        on y.codigo_fipe = acquisition.codigo_fipe
        and y.combustivel = acquisition.combustivel
        and acquisition.age = 0
),

present_values as (
    select
        plate,
        year_of_life as years_kept,
        discount_rate,
        acquisition_price,
        value_at_end,
        sum(operating_and_fixed_costs / pow(1 + discount_rate, year_of_life)) over (
            partition by plate order by year_of_life
            rows between unbounded preceding and current row
        ) as present_value_of_costs
    from yearly
)

select
    plate,
    years_kept,
    round(
        (
            acquisition_price
            - value_at_end / pow(1 + discount_rate, years_kept)
            + present_value_of_costs
        )
        * discount_rate * pow(1 + discount_rate, years_kept)
        / (pow(1 + discount_rate, years_kept) - 1),
        2
    ) as equivalent_annual_cost
from present_values
