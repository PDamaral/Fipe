-- Warn (don't fail the build) when a Vehicle can't be evaluated: FIPE does discontinue
-- models, and the agent reports those Vehicles as not evaluable rather than dropping them.
{{ config(severity='warn') }}
select plate, codigo_fipe, combustivel, not_evaluable_reason
from {{ ref('mart_vehicles') }}
where not is_evaluable
