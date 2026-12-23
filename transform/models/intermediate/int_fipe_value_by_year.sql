-- For each FIPE Model and year of life t: the 0 km price it was bought at, and its FIPE
-- Price at the start (age t-1) and end (age t) of that year, from the latest FIPE Snapshot.
-- The one place the cost model reads FIPE values by age.
select
    end_value.codigo_fipe,
    end_value.combustivel,
    end_value.age as year_of_life,
    acquisition.fipe_price as acquisition_price,
    start_value.fipe_price as value_at_start,
    end_value.fipe_price as value_at_end
from {{ ref('int_fipe_age_curve') }} as end_value
inner join {{ ref('int_fipe_age_curve') }} as start_value
    on end_value.codigo_fipe = start_value.codigo_fipe
    and end_value.combustivel = start_value.combustivel
    and start_value.age = end_value.age - 1
inner join {{ ref('int_fipe_age_curve') }} as acquisition
    on end_value.codigo_fipe = acquisition.codigo_fipe
    and end_value.combustivel = acquisition.combustivel
    and acquisition.age = 0
