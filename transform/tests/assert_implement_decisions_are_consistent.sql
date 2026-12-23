-- An Implement can only be transferred while it has useful life left (a transfer EAC), and
-- the decision follows the cheaper Equivalent Annual Cost.
select *
from {{ ref('mart_implement_renewal') }}
where new_equivalent_annual_cost <= 0
    or (decision = 'transfer' and transfer_equivalent_annual_cost is null)
    or (decision = 'transfer'
        and transfer_equivalent_annual_cost > new_equivalent_annual_cost)
    or (decision = 'buy new'
        and transfer_equivalent_annual_cost < new_equivalent_annual_cost)
