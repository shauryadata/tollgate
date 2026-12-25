-- P16. Gate 2B's table of effort steps inside one model, per family: the paired difference with its interval,
-- the ratio of the costs, and how often each arm thought and was cut off.
with steps as (
    select steps.*
    from {{ ref('mart_effort_steps') }} as steps
    inner join {{ ref('dim_arms') }} as from_arms
        on steps.from_arm = from_arms.arm
    inner join {{ ref('dim_arms') }} as to_arms
        on steps.to_arm = to_arms.arm
    where
        steps.kind = 'step'
        and steps.workload <> 'pooled'
        and from_arms.is_in_claude5
        and to_arms.is_in_claude5
),

arms as (
    select
        family,
        arm,
        count(*) as answers,
        {{ count_where('has_thought') }} as thought,
        {{ count_where('is_cut_off') }} as cut_off
    from {{ ref('fct_answers') }}
    where is_main
    group by family, arm
)

select
    steps.workload as family,
    steps.from_arm,
    steps.to_arm,
    steps.tasks,
    steps.quality_difference as difference,
    {{ paired_bound('steps.quality_difference', '(steps.tasks_better + steps.tasks_worse)', 'steps.tasks', 'low') }}
        as low,
    {{ paired_bound('steps.quality_difference', '(steps.tasks_better + steps.tasks_worse)', 'steps.tasks', 'high') }}
        as high,
    steps.tasks_better as better,
    steps.tasks_worse as worse,
    steps.cost_ratio,
    {{ share_columns('from_arm.thought', 'from_arm.answers', 'from_thought') }},
    {{ share_columns('from_arm.cut_off', 'from_arm.answers', 'from_cut_off') }},
    {{ share_columns('to_arm.thought', 'to_arm.answers', 'to_thought') }},
    {{ share_columns('to_arm.cut_off', 'to_arm.answers', 'to_cut_off') }}
from steps
inner join arms as from_arm
    on
        steps.workload = from_arm.family
        and steps.from_arm = from_arm.arm
inner join arms as to_arm
    on
        steps.workload = to_arm.family
        and steps.to_arm = to_arm.arm
