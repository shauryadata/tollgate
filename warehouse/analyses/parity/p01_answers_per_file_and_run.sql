-- P01. Every row of the three score files is in the fact, once.
select
    source_file,
    run,
    count(*) as answers
from {{ ref('fct_answers') }}
group by source_file, run
