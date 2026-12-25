-- P06. Every effort step of every model, and each new arm against `opus-xhigh`. The interval is a bootstrap and
-- stays in Python.
select
    kind,
    workload,
    from_arm,
    to_arm,
    tasks,
    quality_difference,
    tasks_better,
    tasks_worse,
    cost_ratio,
    added_cost_usd,
    usd_per_extra_right_answer
from {{ ref('mart_effort_steps') }}
