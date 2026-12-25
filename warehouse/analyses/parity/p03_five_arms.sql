-- P03. Gate 2B's table of single arms: the five Claude arms in each workload.
select
    workload,
    arm,
    tasks,
    effective_tasks,
    {{ weighted_share_columns('quality_share', 'effective_tasks', 'quality') }},
    list_cost_usd,
    cost_share_of_reference,
    {{ weighted_share_columns('cut_off_share', 'effective_tasks', 'cut_off') }},
    {{ weighted_share_columns('refused_share', 'effective_tasks', 'refused') }},
    {{ weighted_share_columns('unreadable_share', 'effective_tasks', 'unreadable') }}
from {{ ref('mart_arm_summary') }}
where menu = 'claude5'
