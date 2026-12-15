select
    vehicle_class,
    label as vehicle_class_label,
    ipva_rate,
    insurance_rate,
    licensing_cost
from {{ source('raw', 'class_assumptions') }}
