-- Question: How many main tasks did no arm get right?
-- Read it: A row is a family. The first step, named `per_task`, counts the arms that were right on each task.
-- The second step keeps the tasks where that count is 0.
with per_task as (
    select
        task_id,
        family,
        sum(quality) as arms_right
    from {{ ref('fct_answers') }}
    where is_main
    group by task_id, family
)

select
    family,
    count(*) as tasks_no_arm_got_right
from per_task
where arms_right = 0
group by family
order by family
