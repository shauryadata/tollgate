-- The rows of the main tables: the first answer of each arm of a menu to each evaluation task.
-- A task is in a menu's table only if every arm of the menu answered it, so all arms are compared on the same
-- tasks. This is `effort.table`.
with candidates as (
    select
        menus.menu,
        answers.answer_id,
        answers.task_id,
        answers.arm,
        answers.family,
        answers.category,
        answers.quality,
        answers.outcome,
        answers.is_refused,
        answers.is_cut_off,
        answers.is_unreadable,
        answers.has_thought,
        answers.input_tokens,
        answers.output_tokens,
        answers.thinking_tokens,
        answers.list_cost_usd,
        answers.billed_cost_usd
    from {{ ref('int_answers') }} as answers
    inner join {{ ref('seed_menus') }} as menus
        on answers.arm = menus.arm
    where answers.is_main
),

menu_sizes as (
    select
        menu,
        count(*) as arms
    from {{ ref('seed_menus') }}
    group by menu
),

answered_by as (
    select
        menu,
        task_id,
        count(*) as arms
    from candidates
    group by menu, task_id
)

select candidates.*
from candidates
inner join answered_by
    on
        candidates.menu = answered_by.menu
        and candidates.task_id = answered_by.task_id
inner join menu_sizes
    on
        answered_by.menu = menu_sizes.menu
        and answered_by.arms = menu_sizes.arms
