-- How each Vehicle's costs compare with its Vehicle Class curve, per cost component. Fuel
-- compares liters, not money: it measures the Vehicle's efficiency, so a change in fuel
-- price (a what-if scenario) still reaches its costs.
-- (ADR 0008): observed cost over the months of history divided by what the class curve
-- expects for those same months (one twelfth of the yearly curve at that year of life).
-- Only months that report a component count for it (Operational Events report some, not
-- all). A Vehicle without history, or a component the class expects nothing of, stays 1.0.
with history as (
    select
        h.*,
        v.vehicle_class,
        h.calendar_year - v.ano_modelo + 1 as year_of_life
    from {{ ref('stg_vehicle_monthly_history') }} as h
    inner join {{ ref('int_vehicles') }} as v on h.plate = v.plate
),

compared as (
    select
        h.plate,
        sum(h.fuel_liters) as fuel_observed,
        sum(case when h.fuel_liters is not null then c.fuel_liters / 12 end) as fuel_expected,
        sum(h.preventive_cost) as preventive_observed,
        sum(case when h.preventive_cost is not null then c.preventive_maintenance / 12 end) as preventive_expected,
        sum(h.corrective_cost) as corrective_observed,
        sum(case when h.corrective_cost is not null then c.corrective_maintenance / 12 end) as corrective_expected,
        sum(h.tire_cost) as tires_observed,
        sum(case when h.tire_cost is not null then c.tires / 12 end) as tires_expected,
        sum(h.downtime_days) as downtime_observed,
        sum(case when h.downtime_days is not null then c.downtime_days / 12 end) as downtime_expected
    from history as h
    inner join {{ ref('int_class_cost_curve') }} as c
        on h.vehicle_class = c.vehicle_class and h.year_of_life = c.year_of_life
    group by h.plate
)

select
    v.plate,
    coalesce(fuel_observed / nullif(fuel_expected, 0), 1.0) as fuel_factor,
    coalesce(preventive_observed / nullif(preventive_expected, 0), 1.0) as preventive_factor,
    coalesce(corrective_observed / nullif(corrective_expected, 0), 1.0) as corrective_factor,
    coalesce(tires_observed / nullif(tires_expected, 0), 1.0) as tires_factor,
    coalesce(downtime_observed / nullif(downtime_expected, 0), 1.0) as downtime_factor
from {{ ref('int_vehicles') }} as v
left join compared as c on v.plate = c.plate
