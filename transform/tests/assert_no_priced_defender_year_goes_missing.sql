-- Every year a Defender can be priced must reach the keep-cost mart. The mart inner-joins
-- its Challenger, so a Defender whose Challenger went missing would silently drop out of the
-- Renewal Candidates; this fails the build instead.
select y.plate, y.year_of_life
from {{ ref('int_vehicle_yearly_cost') }} as y
left join {{ ref('mart_vehicle_keep_cost') }} as k
    on y.plate = k.plate and y.year_of_life = k.year_of_life
where k.plate is null
