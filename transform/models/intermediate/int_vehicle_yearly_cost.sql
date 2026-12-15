-- One row per Vehicle per year of life so far, with its cost components (unrounded).
-- Depreciation: drop in FIPE Price between the ages at the start and end of the year.
-- Fixed Costs: IPVA and insurance on the value at the start of the year, plus licensing.
with years as (
    select
        *,
        unnest(range(1, age + 1)) as year_of_life
    from {{ ref('int_vehicles') }}
)

select
    y.plate,
    y.codigo_fipe,
    y.combustivel,
    y.year_of_life,
    start_value.fipe_price as value_at_start,
    end_value.fipe_price as value_at_end,
    start_value.fipe_price - end_value.fipe_price as depreciation,
    (y.ipva_rate + y.insurance_rate) * start_value.fipe_price + y.licensing_cost as fixed_costs
from years as y
inner join {{ ref('int_fipe_age_curve') }} as start_value
    on y.codigo_fipe = start_value.codigo_fipe
    and y.combustivel = start_value.combustivel
    and start_value.age = y.year_of_life - 1
inner join {{ ref('int_fipe_age_curve') }} as end_value
    on y.codigo_fipe = end_value.codigo_fipe
    and y.combustivel = end_value.combustivel
    and end_value.age = y.year_of_life
