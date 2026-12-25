-- Two arms of the wide menu on the same tasks: how often both are right, only one, or neither.
-- `scope` is a family, or `all` for both families counted task by task, with no weights.
with answers as (
    select
        answers.task_id,
        answers.family,
        answers.arm,
        answers.quality,
        menus.position as arm_order
    from {{ ref('int_main_answers') }} as answers
    inner join {{ ref('seed_menus') }} as menus
        on
            answers.menu = menus.menu
            and answers.arm = menus.arm
    where answers.menu = 'wide'
),

scoped as (
    select
        'all' as scope,
        task_id,
        arm,
        quality,
        arm_order
    from answers
    union all
    select
        family as scope,
        task_id,
        arm,
        quality,
        arm_order
    from answers
)

select
    first_arm.scope || '|' || first_arm.arm || '|' || second_arm.arm as arm_pair_id,
    first_arm.scope,
    first_arm.arm as first_arm,
    second_arm.arm as second_arm,
    count(*) as tasks,
    {{ count_where('first_arm.quality = 1 and second_arm.quality = 1') }} as both_right,
    {{ count_where('first_arm.quality = 1 and second_arm.quality = 0') }} as only_first_right,
    {{ count_where('first_arm.quality = 0 and second_arm.quality = 1') }} as only_second_right,
    {{ count_where('first_arm.quality = 0 and second_arm.quality = 0') }} as neither_right
from scoped as first_arm
inner join scoped as second_arm
    on
        first_arm.scope = second_arm.scope
        and first_arm.task_id = second_arm.task_id
        and first_arm.arm_order < second_arm.arm_order
group by first_arm.scope, first_arm.arm, second_arm.arm
