-- Each Implement with its assumptions and the Discount Rate.
select
    i.implement_id,
    i.plate,
    i.implement_type,
    i.installed_year,
    a.implement_label,
    a.new_price,
    a.useful_life_years,
    a.maintenance_rate,
    a.maintenance_growth_per_year,
    a.transfer_cost,
    a.resale_factor,
    g.discount_rate
from {{ ref('stg_fleet_implements') }} as i
inner join {{ ref('stg_implement_assumptions') }} as a on i.implement_type = a.implement_type
cross join {{ ref('stg_global_assumptions') }} as g
