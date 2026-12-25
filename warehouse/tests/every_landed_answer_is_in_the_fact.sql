-- Every landed row of a score file is in `fct_answers`, once. A join in the models must not lose or double a row.
with landed as (
    select
        source_file,
        count(*) as answers
    from (
        select source_file from {{ ref('stg_pilot_scores') }}
        union all
        select source_file from {{ ref('stg_eval_scores') }}
        union all
        select source_file from {{ ref('stg_eval_token_limit') }}
    ) as files
    group by source_file
),

kept as (
    select
        source_file,
        count(*) as answers
    from {{ ref('fct_answers') }}
    group by source_file
)

select
    landed.source_file,
    landed.answers as landed_answers,
    kept.answers as kept_answers
from landed
left join kept
    on landed.source_file = kept.source_file
where kept.answers is null or landed.answers <> kept.answers
