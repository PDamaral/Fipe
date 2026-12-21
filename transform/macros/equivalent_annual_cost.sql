{#
  Equivalent Annual Cost of keeping a subject (a Vehicle or a Challenger) for n years
  (ADR 0003), from a relation with one row per subject per year of life holding:
  `key` columns, year_of_life, value_at_end, acquisition_price, discount_rate and
  operating_and_fixed_costs:

    EAC(n) = (acquisition price - FIPE Price at age n / (1+i)^n
              + sum over t <= n of yearly costs / (1+i)^t) * CRF(i, n)
#}
{% macro equivalent_annual_cost(yearly, key) %}
with present_values as (
    select
        {{ key }},
        year_of_life as years_kept,
        discount_rate,
        acquisition_price,
        value_at_end,
        sum(operating_and_fixed_costs / pow(1 + discount_rate, year_of_life)) over (
            partition by {{ key }} order by year_of_life
            rows between unbounded preceding and current row
        ) as present_value_of_costs
    from {{ yearly }}
)

select
    {{ key }},
    years_kept,
    round(
        (
            acquisition_price
            - value_at_end / pow(1 + discount_rate, years_kept)
            + present_value_of_costs
        )
        * {{ capital_recovery_factor('discount_rate', 'years_kept') }},
        2
    ) as equivalent_annual_cost
from present_values
{% endmacro %}
