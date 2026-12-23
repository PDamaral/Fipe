{# The cost components of a year of ownership, in the order the agent reports them. #}
{% macro cost_components() %}
    {{ return(['depreciation', 'fuel', 'preventive_maintenance', 'corrective_maintenance',
               'tires', 'fixed_costs', 'downtime_cost', 'total_cost']) }}
{% endmacro %}
