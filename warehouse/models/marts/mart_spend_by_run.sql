-- A run: what it was projected to cost before it started and when it was sent, what it was billed, and how much of
-- its gate's cap was used after it. This is `report.spend_summary`.
with sent as (
    select
        run,
        gate,
        count(*) as chunks,
        {{ whole_sum('requests') }} as requests,
        sum(projected_usd) as projected_when_sent_usd,
        sum(worst_case_usd) as worst_case_usd,
        sum(billed_usd) as billed_usd
    from {{ ref('int_spend_chunks') }}
    group by run, gate
),

planned as (
    select
        run,
        sum(projected_usd) as projected_before_usd
    from {{ ref('int_plans') }}
    group by run
)

select
    sent.run,
    sent.gate,
    runs.position as run_order,
    sent.chunks,
    sent.requests,
    planned.projected_before_usd,
    sent.projected_when_sent_usd,
    sent.worst_case_usd,
    sent.billed_usd,
    sum(sent.billed_usd) over (
        partition by sent.gate
        order by runs.position
        rows between unbounded preceding and current row
    ) as gate_billed_so_far_usd,
    caps.cap_usd,
    caps.cap_usd - sum(sent.billed_usd) over (
        partition by sent.gate
        order by runs.position
        rows between unbounded preceding and current row
    ) as cap_left_usd
from sent
inner join {{ ref('seed_runs') }} as runs
    on sent.run = runs.run
inner join {{ ref('seed_caps') }} as caps
    on sent.gate = caps.gate
left join planned
    on sent.run = planned.run
