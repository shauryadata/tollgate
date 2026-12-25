-- A budget, a menu, and a category: where the category plan sends the category, and what that gives on all tasks.
-- The plan is fitted on all evaluation tasks and scored on the same tasks. So its quality and its cost are in
-- sample: they are what the plan says about the answers it was made from, and not what a router gains on new tasks.
with routed as (
    -- Each main answer with the share of its category that the plan sends to its arm.
    select
        plan.menu,
        plan.budget_share,
        answers.category,
        answers.family,
        answers.task_id,
        plan.routed_share,
        answers.quality,
        answers.list_cost_usd,
        weights.weight,
        weights.table_tasks
    from {{ ref('stg_category_plan') }} as plan
    inner join {{ ref('int_main_answers') }} as answers
        on
            plan.menu = answers.menu
            and plan.category = answers.category
            and plan.arm = answers.arm
    inner join {{ ref('int_task_weights') }} as weights
        on
            answers.menu = weights.menu
            and answers.task_id = weights.task_id
            and weights.workload = 'pooled'
),

by_category as (
    select
        menu,
        budget_share,
        category,
        family,
        count(distinct task_id) as tasks,
        max(table_tasks) as table_tasks,
        sum(routed_share * weight) as weight_sum,
        sum(routed_share * quality * weight) as quality_weighted,
        sum(routed_share * list_cost_usd * weight) as list_cost_weighted
    from routed
    group by menu, budget_share, category, family
),

ranked as (
    select
        menu,
        budget_share,
        category,
        arm,
        routed_share,
        row_number() over (
            partition by menu, budget_share, category
            order by routed_share desc, arm asc
        ) as place,
        count(*) over (partition by menu, budget_share, category) as arms_used
    from {{ ref('stg_category_plan') }}
)

select
    by_category.menu || '|' || {{ to_text('by_category.budget_share') }} || '|' || by_category.category as plan_id,
    by_category.menu,
    by_category.budget_share,
    by_category.category,
    by_category.family,
    by_category.tasks,
    by_category.weight_sum / by_category.table_tasks as workload_share,
    first_choice.arms_used,
    first_choice.arm as main_arm,
    first_choice.routed_share as main_arm_share,
    second_choice.arm as second_arm,
    second_choice.routed_share as second_arm_share,
    by_category.quality_weighted / by_category.weight_sum as quality_in_sample_share,
    by_category.list_cost_weighted / by_category.weight_sum as list_cost_in_sample_usd
from by_category
inner join ranked as first_choice
    on
        by_category.menu = first_choice.menu
        and by_category.budget_share = first_choice.budget_share
        and by_category.category = first_choice.category
        and first_choice.place = 1
left join ranked as second_choice
    on
        by_category.menu = second_choice.menu
        and by_category.budget_share = second_choice.budget_share
        and by_category.category = second_choice.category
        and second_choice.place = 2
