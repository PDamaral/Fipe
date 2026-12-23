-- Average cost of the Vehicles of each Vehicle Class at each completed year of life.
select
    vehicle_class,
    year_of_life,
    count(*) as vehicles,
    {%- for component in cost_components() %}
    round(avg({{ component }}), 2) as {{ component }}{{ "," if not loop.last }}
    {%- endfor %}
from {{ ref('int_vehicle_past_cost') }}
group by vehicle_class, year_of_life
