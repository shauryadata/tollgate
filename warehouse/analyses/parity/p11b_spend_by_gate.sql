-- P11, second part. Each gate: the totals of its runs, and its cap.
select
    gate,
    {{ whole_sum('requests') }} as requests,
    sum(coalesce(projected_before_usd, 0.0)) as projected_before_usd,
    sum(projected_when_sent_usd) as projected_when_sent_usd,
    sum(billed_usd) as billed_usd,
    max(cap_usd) as cap_usd
from {{ ref('mart_spend_by_run') }}
group by gate
