-- Question: How many answers did each gate collect, and how many were right?
-- Read it: A row is a gate. `group by` makes one row out of all the answers of a gate.
select
    gate,
    count(*) as answers,
    sum(quality) as right_answers
from {{ ref('fct_answers') }}
group by gate
order by gate
