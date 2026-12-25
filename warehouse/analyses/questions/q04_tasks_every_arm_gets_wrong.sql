-- Question: Which tasks does every arm get wrong, and how many of them carry a flag?
-- Read it: A row is a family and how many of the seven arms were right on a task. The row with 0 holds the tasks
-- that no arm solved. A flag marks a task whose key or tests are in doubt, so a high share of flags there says
-- that part of what looks like a hard task is a wrong task.
with seven_arms as (
    select count(*) as arms
    from {{ ref('dim_arms') }}
    where is_in_wide
),

per_task as (
    select
        answers.task_id,
        answers.family,
        count(*) as arms_asked,
        sum(answers.quality) as arms_right
    from {{ ref('fct_answers') }} as answers
    where answers.is_main
    group by answers.task_id, answers.family
),

complete as (
    -- Only the tasks that all seven arms answered, as in the reports.
    select per_task.*
    from per_task
    cross join seven_arms
    where per_task.arms_asked = seven_arms.arms
),

flagged as (
    select
        complete.family,
        complete.arms_right,
        count(*) as tasks,
        {{ count_where('tasks.is_flagged') }} as flagged_tasks
    from complete
    inner join {{ ref('dim_tasks') }} as tasks
        on complete.task_id = tasks.task_id
    group by complete.family, complete.arms_right
)

select
    family,
    arms_right,
    tasks,
    round(100 * {{ ratio('tasks', 'sum(tasks) over (partition by family)') }}, 2) as percent_of_the_family,
    flagged_tasks,
    round(100 * {{ ratio('flagged_tasks', 'tasks') }}, 1) as flagged_percent,
    sum(tasks) over (partition by family order by arms_right) as tasks_with_at_most_this_many_right
from flagged
order by family, arms_right
