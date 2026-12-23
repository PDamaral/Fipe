-- Warns, doesn't fail: a Renewal's net capital can be negative for real when FIPE prices a
-- used Vehicle above the 0 km one (as in 2021's parts shortage). Worth a look, not a stop.
{{ config(severity='warn') }}
select plate, calendar_year, challenger_price, defender_resale_value, capital
from {{ ref('mart_renewal_capital') }}
where capital < 0
