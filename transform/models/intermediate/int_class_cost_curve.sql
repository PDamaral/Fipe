-- Expected yearly operating cost of a Vehicle Class at each year of life (ADR 0008),
-- before any Vehicle's own history scales it.
with years as (
    select
        c.*,
        unnest(range(1, g.max_horizon_years + 1)) as year_of_life
    from {{ ref('stg_class_assumptions') }} as c
    cross join {{ ref('stg_global_assumptions') }} as g
)

select
    y.vehicle_class,
    y.year_of_life,
    12 * y.km_per_month as km,
    12 * y.km_per_month / y.km_per_liter
        * pow(1 + y.consumption_worsening_per_year, y.year_of_life - 1) as fuel_liters,
    12 * y.km_per_month / y.km_per_liter
        * pow(1 + y.consumption_worsening_per_year, y.year_of_life - 1) * f.fuel_price as fuel,
    12 * y.km_per_month * y.preventive_cost_per_km as preventive_maintenance,
    12 * y.km_per_month * y.corrective_cost_per_km_new
        * pow(1 + y.corrective_growth_per_year, y.year_of_life - 1) as corrective_maintenance,
    12 * y.km_per_month * y.tire_cost_per_km as tires,
    y.downtime_days_per_year_new
        * pow(1 + y.downtime_growth_per_year, y.year_of_life - 1) as downtime_days,
    y.downtime_days_per_year_new
        * pow(1 + y.downtime_growth_per_year, y.year_of_life - 1) * y.rental_day_rate
        as downtime_cost
from years as y
inner join {{ ref('stg_fuel_prices') }} as f on y.fuel = f.fuel
