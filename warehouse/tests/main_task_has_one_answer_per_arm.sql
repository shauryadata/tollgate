-- Every evaluation task has exactly one main answer from every arm of the wide menu, so every arm is measured on
-- the same tasks. A row here is a task and an arm with no answer, or with more than one.
with expected as (
    select
        tasks.task_id,
        menus.arm
    from {{ ref('dim_tasks') }} as tasks
    cross join {{ ref('dim_menu_arms') }} as menus
    where
        tasks.split = 'eval'
        and menus.menu = 'wide'
),

found as (
    select
        task_id,
        arm,
        count(*) as answers
    from {{ ref('fct_answers') }}
    where is_main
    group by task_id, arm
)

select
    expected.task_id,
    expected.arm,
    coalesce(found.answers, 0) as answers
from expected
left join found
    on
        expected.task_id = found.task_id
        and expected.arm = found.arm
where coalesce(found.answers, 0) <> 1
