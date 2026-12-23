-- Each year's total in the Renewal Plan is the sum of that year's Renewal Capital.
select y.plan_year, y.total_renewal_capital, coalesce(sum(p.renewal_capital), 0) as summed
from {{ ref('mart_renewal_plan_by_year') }} as y
left join {{ ref('mart_renewal_plan') }} as p on y.plan_year = p.renewal_year
group by y.plan_year, y.total_renewal_capital
having abs(y.total_renewal_capital - coalesce(sum(p.renewal_capital), 0)) > 0.005
