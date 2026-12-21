{# Fixed Costs for a year: IPVA and insurance on the value at the start of the year, plus
   licensing. #}
{% macro fixed_costs(ipva_rate, insurance_rate, licensing_cost, value_at_start) %}
    (({{ ipva_rate }} + {{ insurance_rate }}) * {{ value_at_start }} + {{ licensing_cost }})
{% endmacro %}

{# Everything a year of ownership costs except Depreciation (which the acquisition and
   resale terms of an Equivalent Annual Cost carry). #}
{% macro operating_and_fixed_costs(prefix='') %}
    ({{ prefix }}fuel + {{ prefix }}preventive_maintenance + {{ prefix }}corrective_maintenance
     + {{ prefix }}tires + {{ prefix }}fixed_costs + {{ prefix }}downtime_cost)
{% endmacro %}

{# Spreads a present value into n equal end-of-year payments at rate i:
   i (1+i)^n / ((1+i)^n - 1). #}
{% macro capital_recovery_factor(rate, years) %}
    ({{ rate }} * pow(1 + {{ rate }}, {{ years }}) / (pow(1 + {{ rate }}, {{ years }}) - 1))
{% endmacro %}

{# An Implement's straight-line book value at a given age, never below zero. #}
{% macro implement_book_value(new_price, age, useful_life_years) %}
    ({{ new_price }} * greatest(0, 1 - {{ age }} / {{ useful_life_years }}))
{% endmacro %}

{# What a used Implement resells for: its book value times the resale factor. #}
{% macro implement_resale_value(new_price, age, useful_life_years, resale_factor) %}
    ({{ implement_book_value(new_price, age, useful_life_years) }} * {{ resale_factor }})
{% endmacro %}

{# An Implement's maintenance in a year it starts at a given age: a share of its new price,
   growing with age. #}
{% macro implement_maintenance(new_price, maintenance_rate, growth, age) %}
    ({{ new_price }} * {{ maintenance_rate }} * pow(1 + {{ growth }}, {{ age }}))
{% endmacro %}
