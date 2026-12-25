-- P04. Gate 2C's table of the seven arms on the same tasks, in each workload.
select
    workload,
    arm,
    tasks,
    effective_tasks,
    {{ weighted_share_columns('quality_share', 'effective_tasks', 'quality') }},
    list_cost_usd,
    cost_share_of_reference,
    billed_cost_usd,
    input_tokens,
    output_tokens,
    thinking_tokens,
    {{ weighted_share_columns('thought_share', 'effective_tasks', 'thought') }},
    {{ weighted_share_columns('cut_off_share', 'effective_tasks', 'cut_off') }},
    {{ weighted_share_columns('refused_share', 'effective_tasks', 'refused') }},
    {{ weighted_share_columns('unreadable_share', 'effective_tasks', 'unreadable') }}
from {{ ref('mart_arm_summary') }}
where menu = 'wide'
