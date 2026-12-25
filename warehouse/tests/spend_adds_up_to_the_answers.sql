-- The spend tables add up to the answers. For every run, arm and family, the billed dollars of the chunks equal
-- the billed dollars of the answers, and the requests of the chunks equal the attempts of the answers.
-- The judge's chunks are compared with the verdicts. A row here is a group where the two sides differ.
with from_chunks as (
    select
        run,
        arm,
        family,
        sum(requests) as requests,
        sum(billed_usd) as billed_usd
    from {{ ref('int_spend_chunks') }}
    group by run, arm, family
),

answers as (
    select
        run,
        arm,
        family,
        attempts,
        billed_cost_usd
    from {{ ref('fct_answers') }}
    union all
    select
        'judge' as run,
        'haiku-off' as arm,
        'verdict' as family,
        1 as attempts,
        billed_cost_usd
    from {{ ref('fct_judge_verdicts') }}
),

from_answers as (
    select
        run,
        arm,
        family,
        sum(attempts) as requests,
        sum(billed_cost_usd) as billed_usd
    from answers
    group by run, arm, family
)

select
    coalesce(from_chunks.run, from_answers.run) as run,
    coalesce(from_chunks.arm, from_answers.arm) as arm,
    coalesce(from_chunks.family, from_answers.family) as family,
    from_chunks.requests as requests_of_chunks,
    from_answers.requests as requests_of_answers,
    from_chunks.billed_usd as billed_of_chunks_usd,
    from_answers.billed_usd as billed_of_answers_usd
from from_chunks
full outer join from_answers
    on
        from_chunks.run = from_answers.run
        and from_chunks.arm = from_answers.arm
        and from_chunks.family = from_answers.family
where
    from_chunks.run is null
    or from_answers.run is null
    or from_chunks.requests <> from_answers.requests
    or abs(from_chunks.billed_usd - from_answers.billed_usd) > {{ var('cost_tolerance') }} * from_chunks.billed_usd
