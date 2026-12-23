-- Every mart the agent reads has one row per key; a duplicate would double-count capital
-- or list a Vehicle twice.
select 'mart_vehicle_keep_cost' as mart, plate || '|' || calendar_year as key, count(*) as rows
from {{ ref('mart_vehicle_keep_cost') }} group by 1, 2 having count(*) > 1
union all
select 'mart_renewal_capital', plate || '|' || calendar_year, count(*)
from {{ ref('mart_renewal_capital') }} group by 1, 2 having count(*) > 1
union all
select 'mart_implement_renewal', implement_id || '|' || calendar_year, count(*)
from {{ ref('mart_implement_renewal') }} group by 1, 2 having count(*) > 1
union all
select 'mart_challengers', vehicle_class || '|' || codigo_fipe || '|' || combustivel, count(*)
from {{ ref('mart_challengers') }} group by 1, 2 having count(*) > 1
union all
select 'mart_vehicle_equivalent_annual_cost', plate || '|' || years_kept, count(*)
from {{ ref('mart_vehicle_equivalent_annual_cost') }} group by 1, 2 having count(*) > 1
