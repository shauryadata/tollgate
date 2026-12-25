-- Two arms compared on the same tasks: what the second adds in quality, and what it adds in cost.
-- A `step` is one step up in effort inside one model. `against_reference` is a new arm against `opus-xhigh`.
-- This is `effort.difference`, without its bootstrap interval, which stays in Python.
with pairs as (
    select
        steps.kind,
        steps.position as step_order,
        weights.workload,
        steps.from_arm,
        steps.to_arm,
        (to_answers.quality - from_answers.quality) * weights.weight as weighted_difference,
        from_answers.list_cost_usd * weights.weight as from_cost_weighted,
        to_answers.list_cost_usd * weights.weight as to_cost_weighted
    from {{ ref('seed_effort_steps') }} as steps
    inner join {{ ref('int_main_answers') }} as from_answers
        on
            steps.from_arm = from_answers.arm
            and from_answers.menu = 'wide'
    inner join {{ ref('int_main_answers') }} as to_answers
        on
            steps.to_arm = to_answers.arm
            and to_answers.menu = 'wide'
            and from_answers.task_id = to_answers.task_id
    inner join {{ ref('int_task_weights') }} as weights
        on
            from_answers.task_id = weights.task_id
            and weights.menu = 'wide'
),

summed as (
    select
        kind,
        step_order,
        workload,
        from_arm,
        to_arm,
        count(*) as tasks,
        sum(weighted_difference) / count(*) as quality_difference,
        {{ count_where('weighted_difference > 0') }} as tasks_better,
        {{ count_where('weighted_difference < 0') }} as tasks_worse,
        sum(from_cost_weighted) / count(*) as from_list_cost_usd,
        sum(to_cost_weighted) / count(*) as to_list_cost_usd
    from pairs
    group by kind, step_order, workload, from_arm, to_arm
)

select
    kind || '|' || workload || '|' || from_arm || '|' || to_arm as effort_step_id,
    kind,
    step_order,
    workload,
    from_arm,
    to_arm,
    tasks,
    quality_difference,
    tasks_better,
    tasks_worse,
    from_list_cost_usd,
    to_list_cost_usd,
    to_list_cost_usd / from_list_cost_usd as cost_ratio,
    to_list_cost_usd - from_list_cost_usd as added_cost_usd,
    -- What one more right answer costs if every task takes the step. Empty if the step buys none.
    case
        when quality_difference > 0 and to_list_cost_usd - from_list_cost_usd > 0
            then (to_list_cost_usd - from_list_cost_usd) / quality_difference
    end as usd_per_extra_right_answer
from summed
