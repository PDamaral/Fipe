-- What an Implement decision takes at Renewal (a transfer cost, or a new price less the old
-- one's resale) depends only on the assumptions catalog: negative means a broken entry.
select implement_id, plate, calendar_year, decision, capital
from {{ ref('mart_implement_renewal') }}
where capital < 0
