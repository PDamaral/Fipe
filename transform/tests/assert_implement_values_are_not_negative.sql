-- Book value and maintenance of an Implement are never negative.
select *
from {{ ref('mart_implements') }}
where book_value < 0 or maintenance_this_year < 0 or age < 0
