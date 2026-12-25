-- Every chunk of requests that any gate sent, with its gate and its day. A chunk is a batch, or one request.
with chunks as (
    select * from {{ ref('stg_pilot_spend') }}
    union all
    select * from {{ ref('stg_eval_spend') }}
    union all
    select * from {{ ref('stg_effort_spend') }}
)

select
    chunks.chunk_id,
    runs.gate,
    chunks.run,
    chunks.arm,
    chunks.family,
    chunks.mode,
    chunks.requests,
    chunks.projected_usd,
    chunks.worst_case_usd,
    chunks.billed_usd,
    chunks.basis,
    chunks.sent_at,
    {{ day_of('chunks.sent_at') }} as sent_on
from chunks
inner join {{ ref('seed_runs') }} as runs
    on chunks.run = runs.run
