-- P22. The multiple-choice tasks of the pilot that the best arm misses, how many other arms pick the same wrong
-- letter, how many of the bank's models get each right, and the tasks where a crowd of arms agrees against the key.
with first_answers as (
    select
        task_id,
        arm,
        quality,
        parsed_answer
    from {{ ref('fct_answers') }}
    where
        source_file = 'results/live/pilot_scores.csv'
        and run = 'p1'
        and family = 'mmlu_pro'
),

ranked as (
    select
        arm,
        row_number() over (order by avg({{ to_number('quality') }}) desc, arm asc) as place
    from first_answers
    group by arm
),

best as (
    select arm
    from ranked
    where place = 1
),

missed as (
    select
        first_answers.task_id,
        first_answers.parsed_answer
    from first_answers
    inner join best
        on first_answers.arm = best.arm
    where
        first_answers.quality = 0
        and first_answers.parsed_answer is not null
),

same_letter as (
    select
        first_answers.arm,
        {{ count_where('first_answers.parsed_answer = missed.parsed_answer') }} as n
    from first_answers
    inner join missed
        on first_answers.task_id = missed.task_id
    where first_answers.arm not in (select best.arm from best)
    group by first_answers.arm
),

crowds as (
    select
        first_answers.task_id,
        first_answers.parsed_answer,
        max(case when first_answers.arm in (select best.arm from best) then 1 else 0 end) as with_the_best_arm
    from first_answers
    where
        first_answers.quality = 0
        and first_answers.parsed_answer is not null
    group by first_answers.task_id, first_answers.parsed_answer
    having count(distinct first_answers.arm) >= 3
),

bank_right as (
    select
        missed.task_id,
        {{ count_where('bank_answers.quality_bank = 1') }} as n
    from missed
    left join {{ ref('fct_bank_answers') }} as bank_answers
        on missed.task_id = bank_answers.task_id
    group by missed.task_id
)

select
    'missed by the best arm' as what,
    best.arm as part,
    (select count(*) from missed) as n
from best

union all

select
    'same wrong letter' as what,
    arm as part,
    n
from same_letter

union all

select
    'crowd against the key' as what,
    'tasks' as part,
    count(*) as n
from crowds

union all

select
    'crowd against the key' as what,
    'with the best arm' as part,
    {{ whole_sum('with_the_best_arm') }} as n
from crowds

union all

select
    'bank models right' as what,
    task_id as part,
    n
from bank_right
