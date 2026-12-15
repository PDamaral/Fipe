select
    vehicle_class,
    label as vehicle_class_label,
    km_per_month,
    fuel,
    km_per_liter,
    consumption_worsening_per_year,
    preventive_cost_per_km,
    corrective_cost_per_km_new,
    corrective_growth_per_year,
    tire_cost_per_km,
    downtime_days_per_year_new,
    downtime_growth_per_year,
    rental_day_rate,
    ipva_rate,
    insurance_rate,
    licensing_cost
from {{ source('raw', 'class_assumptions') }}
