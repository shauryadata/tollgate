-- P10, fifth part. Refused and cut-off answers of the two arms that Gate 2C added, by run and family.
select
    answers.arm,
    answers.run,
    answers.family,
    count(*) as answers,
    {{ count_where('answers.is_refused') }} as refused,
    {{ count_where('answers.is_cut_off') }} as cut_off
from {{ ref('fct_answers') }} as answers
inner join {{ ref('dim_arms') }} as arms
    on answers.arm = arms.arm
where
    answers.is_counted
    and answers.status = 'succeeded'
    and arms.is_in_wide
    and not arms.is_in_claude5
group by answers.arm, answers.run, answers.family
