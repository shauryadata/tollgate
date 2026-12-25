-- P11, first part. Each run: requests, both projections, and the bill. A run with no projection before it has 0.
select
    gate,
    run,
    requests,
    coalesce(projected_before_usd, 0.0) as projected_before_usd,
    projected_when_sent_usd,
    billed_usd
from {{ ref('mart_spend_by_run') }}
