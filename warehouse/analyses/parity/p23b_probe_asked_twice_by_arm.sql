-- P23, second part. On the tasks where the probe's two answers differ, and on those where they agree: how often
-- each arm of Gate 2B is right on its first answer.
with twice as (
    select answers.task_id
    from {{ ref('fct_answers') }} as answers
    inner join {{ ref('dim_arms') }} as arms
        on answers.arm = arms.arm
    where
        answers.is_counted
        and answers.split = 'eval'
        and answers.sample_index = 1
        and answers.status = 'succeeded'
        and arms.is_in_claude5
    group by answers.task_id
    having count(distinct answers.arm) = 5
),

probe as (
    select
        answers.task_id,
        answers.family,
        answers.sample_index,
        answers.is_parsed,
        answers.parsed_answer,
        coalesce(tests.tests_passed, -1) as tests_passed
    from {{ ref('fct_answers') }} as answers
    inner join twice
        on answers.task_id = twice.task_id
    left join {{ ref('fct_public_test_runs') }} as tests
        on answers.answer_id = tests.answer_id
    where
        answers.is_counted
        and answers.arm = 'haiku-med'
),

pairs as (
    select
        first_answer.task_id,
        case
            when first_answer.family = 'livecodebench'
                then first_answer.tests_passed = second_answer.tests_passed
            else
                coalesce(
                    first_answer.is_parsed
                    and second_answer.is_parsed
                    and first_answer.parsed_answer = second_answer.parsed_answer,
                    false
                )
        end as is_same
    from probe as first_answer
    inner join probe as second_answer
        on
            first_answer.task_id = second_answer.task_id
            and first_answer.sample_index = 0
            and second_answer.sample_index = 1
)

select
    answers.family,
    case when pairs.is_same then 'agree' else 'differ' end as answers,
    answers.arm,
    avg({{ to_number('answers.quality') }}) as right_share
from {{ ref('fct_answers') }} as answers
inner join pairs
    on answers.task_id = pairs.task_id
inner join {{ ref('dim_arms') }} as arms
    on answers.arm = arms.arm
where
    answers.is_main
    and arms.is_in_claude5
group by answers.family, case when pairs.is_same then 'agree' else 'differ' end, answers.arm
