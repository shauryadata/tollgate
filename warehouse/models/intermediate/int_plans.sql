-- Every projection that was written down before a run started, with its gate.
with plans as (
    select * from {{ ref('stg_pilot_plans') }}
    union all
    select * from {{ ref('stg_eval_plans') }}
    union all
    select * from {{ ref('stg_effort_plans') }}
)

select
    plans.run || '|' || plans.arm || '|' || plans.family as plan_id,
    runs.gate,
    plans.run,
    plans.arm,
    plans.family,
    plans.requests,
    plans.projected_usd,
    plans.basis,
    plans.planned_at
from plans
inner join {{ ref('seed_runs') }} as runs
    on plans.run = runs.run
