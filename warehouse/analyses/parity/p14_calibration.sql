-- P14. Every arm of the wide menu on the calibration tasks: the five arms of Gate 2B and the two of Gate 2C.
select
    answers.arm,
    answers.family,
    {{ arm_row_columns() }}
from {{ ref('fct_answers') }} as answers
inner join {{ ref('dim_arms') }} as arms
    on answers.arm = arms.arm
where
    answers.is_counted
    and answers.split = 'cal'
    and answers.sample_index = 0
    and arms.is_in_wide
group by answers.arm, answers.family
