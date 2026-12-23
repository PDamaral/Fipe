-- Warns, doesn't fail, on purpose. A Vehicle that can't be evaluated (its FIPE Model left
-- the FIPE Snapshot, or has no 0 km price) is a real-world case: FIPE discontinues models,
-- and the agent reports such Vehicles as not evaluable, never as "keep" (story 8). The
-- synthetic Fleet can't produce one: the generator only picks FIPE Models priced at every
-- age it needs (tested at the tool seam).
{{ config(severity='warn') }}
select plate, codigo_fipe, combustivel, not_evaluable_reason
from {{ ref('mart_vehicles') }}
where not is_evaluable
