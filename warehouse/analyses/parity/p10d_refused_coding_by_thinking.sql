-- P10, fourth part. Refused coding answers of Gates 2A and 2B, apart for answers with and without thinking.
-- The answers that were asked again with a larger token limit are another file and are not counted here.
select
    answers.arm,
    {{ share_columns(
        count_where('answers.is_refused and not answers.has_thought'),
        count_where('not answers.has_thought'),
        'without_thinking'
    ) }},
    {{ share_columns(
        count_where('answers.is_refused and answers.has_thought'),
        count_where('answers.has_thought'),
        'with_thinking'
    ) }}
from {{ ref('fct_answers') }} as answers
inner join {{ ref('dim_arms') }} as arms
    on answers.arm = arms.arm
where
    answers.family = 'livecodebench'
    and answers.status = 'succeeded'
    and answers.gate in ('2A', '2B')
    and answers.source_file in ('results/live/pilot_scores.csv', 'results/live/eval_scores.csv')
    and (arms.is_retired or arms.is_in_claude5)
group by answers.arm
