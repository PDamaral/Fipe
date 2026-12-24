-- Every assumption behind the metrics, with its value and source, for the agent to quote
-- (#29). A starting point to tune to the business, never a measurement of it.
select
    entry,
    scope,
    name,
    value,
    coalesce(source, 'No source given (catalog built in code).') as source
from {{ source('raw', 'assumption_sources') }}
