-- P10, third part. What the two arms that left the menu scored, and how often they were refused.
select
    answers.arm,
    answers.run,
    answers.family,
    count(*) as tasks,
    {{ share_columns(whole_sum('answers.quality'), 'count(*)', 'quality') }},
    {{ share_columns(
        whole_sum('case when not answers.is_refused then answers.quality else 0 end'),
        count_where('not answers.is_refused'),
        'quality_when_answered'
    ) }},
    {{ share_columns(count_where('answers.is_refused'), 'count(*)', 'refused') }},
    {{ share_columns(count_where('answers.is_cut_off'), 'count(*)', 'cut_off') }},
    avg(answers.list_cost_usd) as list_cost_usd
from {{ ref('fct_answers') }} as answers
inner join {{ ref('dim_arms') }} as arms
    on answers.arm = arms.arm
where
    arms.is_retired
    and answers.run in ('p1', 'p2', 'b1', 'c0')
group by answers.arm, answers.run, answers.family
