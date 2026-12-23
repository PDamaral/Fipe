-- Each Vehicle's latest completed year of life next to its Peer Benchmark: the average of
-- the other Vehicles of its Vehicle Class in that same year of life (never itself). With no
-- other Vehicle, there are no peers and no averages.
with totals as (
    select
        vehicle_class,
        year_of_life,
        count(*) as vehicles,
        {%- for component in cost_components() %}
        sum({{ component }}) as {{ component }}_sum{{ "," if not loop.last }}
        {%- endfor %}
    from {{ ref('int_vehicle_past_cost') }}
    group by vehicle_class, year_of_life
)

select
    p.plate,
    p.vehicle_class,
    p.year_of_life,
    t.vehicles - 1 as peers,
    {%- for component in cost_components() %}
    round(p.{{ component }}, 2) as {{ component }},
    round(({{ component }}_sum - p.{{ component }}) / nullif(t.vehicles - 1, 0), 2)
        as {{ component }}_peer_average,
    round(p.{{ component }}
        / nullif(({{ component }}_sum - p.{{ component }}) / nullif(t.vehicles - 1, 0), 0), 2)
        as {{ component }}_ratio{{ "," if not loop.last }}
    {%- endfor %}
from {{ ref('int_vehicle_past_cost') }} as p
inner join {{ ref('int_vehicles') }} as v on p.plate = v.plate and p.year_of_life = v.age
inner join totals as t
    on p.vehicle_class = t.vehicle_class and p.year_of_life = t.year_of_life
