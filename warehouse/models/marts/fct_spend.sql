-- What a gate, a run, and an arm were projected to cost and were billed on one day.
select
    gate || '|' || run || '|' || arm || '|' || {{ to_text('sent_on') }} as spend_id,
    gate,
    run,
    arm,
    sent_on,
    count(*) as chunks,
    {{ whole_sum('requests') }} as requests,
    sum(projected_usd) as projected_usd,
    sum(worst_case_usd) as worst_case_usd,
    sum(billed_usd) as billed_usd
from {{ ref('int_spend_chunks') }}
group by gate, run, arm, sent_on
