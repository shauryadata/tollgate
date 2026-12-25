-- Question: How did each gate's spend run up against its cap, day by day?
-- Read it: A row is a gate and a day. The running total never passes the cap. The last row of a gate is what
-- the gate cost.
with per_day as (
    select
        gate,
        sent_on,
        sum(requests) as requests,
        sum(billed_usd) as billed_usd
    from {{ ref('fct_spend') }}
    group by gate, sent_on
),

caps as (
    select
        gate,
        max(cap_usd) as cap_usd
    from {{ ref('mart_spend_by_run') }}
    group by gate
),

running as (
    select
        per_day.gate,
        per_day.sent_on,
        per_day.requests,
        per_day.billed_usd,
        sum(per_day.billed_usd) over (partition by per_day.gate order by per_day.sent_on) as billed_so_far_usd,
        sum(per_day.requests) over (partition by per_day.gate order by per_day.sent_on) as requests_so_far
    from per_day
)

select
    running.gate,
    running.sent_on,
    running.requests,
    round(running.billed_usd, 4) as billed_usd,
    running.requests_so_far,
    round(running.billed_so_far_usd, 4) as billed_so_far_usd,
    caps.cap_usd,
    round(100 * {{ ratio('running.billed_so_far_usd', 'caps.cap_usd') }}, 1) as percent_of_the_cap_used,
    round(caps.cap_usd - running.billed_so_far_usd, 4) as cap_left_usd
from running
inner join caps
    on running.gate = caps.gate
order by running.gate, running.sent_on
