-- What a Vehicle of each Vehicle Class costs per year on average, by cost component: every
-- completed year of every evaluable Vehicle in the class counts once (a Vehicle-year).
select
    v.vehicle_class,
    v.vehicle_class_label,
    count(*) as vehicle_years,
    {%- for component in cost_components() %}
    round(avg(p.{{ component }}), 2) as {{ component }}{{ "," if not loop.last }}
    {%- endfor %}
from {{ ref('int_vehicle_past_cost') }} as p
inner join (
    select distinct vehicle_class, vehicle_class_label from {{ ref('int_vehicles') }}
) as v on p.vehicle_class = v.vehicle_class
group by v.vehicle_class, v.vehicle_class_label
