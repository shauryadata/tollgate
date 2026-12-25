-- Question: How close was the projection made before each run to the bill?
-- Read it: A row is a run, in the order the runs were sent. A ratio under 1 means the run cost less than was
-- projected. A run with no projection was not planned ahead: a probe, a retry, or the judge.
select
    gate,
    run,
    requests,
    round(projected_before_usd, 4) as projected_before_usd,
    round(projected_when_sent_usd, 4) as projected_when_sent_usd,
    round(billed_usd, 4) as billed_usd,
    round({{ ratio('billed_usd', 'projected_before_usd') }}, 3) as billed_over_projected,
    round(billed_usd - projected_before_usd, 4) as billed_minus_projected_usd,
    case
        when projected_before_usd is not null
            then rank() over (
                order by abs(coalesce({{ ratio('billed_usd', 'projected_before_usd') }}, 1) - 1) desc
            )
    end as place_by_miss
from {{ ref('mart_spend_by_run') }}
order by run_order
