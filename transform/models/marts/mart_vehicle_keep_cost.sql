-- What keeping each Defender for one more year costs, for every calendar year it can be
-- priced, next to its Challenger (ADR 0003). In end-of-year money, so it compares directly
-- with the Challenger's Equivalent Annual Cost:
--   value at start of year x (1 + i) - value at end of year + that year's operating and
--   Fixed Costs
-- A Renewal Candidate is a Defender whose cost of keeping it exceeds its Challenger's.
select
    y.plate,
    v.ano_modelo + y.year_of_life - 1 as calendar_year,
    y.year_of_life,
    round(
        y.value_at_start * (1 + g.discount_rate) - y.value_at_end
        + y.fuel + y.preventive_maintenance + y.corrective_maintenance + y.tires
        + y.fixed_costs + y.downtime_cost,
        2
    ) as keep_one_more_year_cost,
    c.modelo as challenger_fipe_model,
    c.equivalent_annual_cost as challenger_equivalent_annual_cost,
    c.economic_life_years as challenger_economic_life_years,
    round(
        y.value_at_start * (1 + g.discount_rate) - y.value_at_end
        + y.fuel + y.preventive_maintenance + y.corrective_maintenance + y.tires
        + y.fixed_costs + y.downtime_cost
        - c.equivalent_annual_cost,
        2
    ) as savings_from_renewing
from {{ ref('int_vehicle_yearly_cost') }} as y
inner join {{ ref('int_vehicles') }} as v on y.plate = v.plate
cross join {{ ref('stg_global_assumptions') }} as g
inner join {{ ref('mart_challengers') }} as c
    on v.vehicle_class = c.vehicle_class
    and v.codigo_fipe = c.codigo_fipe
    and v.combustivel = c.combustivel
