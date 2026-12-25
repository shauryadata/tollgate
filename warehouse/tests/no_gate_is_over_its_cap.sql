-- No gate was billed more than its cap.
select
    gate,
    max(cap_usd) as cap_usd,
    sum(billed_usd) as billed_usd
from {{ ref('mart_spend_by_run') }}
group by gate
having sum(billed_usd) > max(cap_usd)
