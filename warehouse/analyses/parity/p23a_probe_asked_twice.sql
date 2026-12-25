-- P23, first part. The probe asked the same task twice: how often its two answers differ, and how often each is
-- right. Two multiple-choice answers agree if both give a letter and it is the same one. Two coding answers agree
-- if both pass the same number of public tests.
with twice as (
    -- The evaluation tasks that all five arms of Gate 2B answered a second time.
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
        answers.quality,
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
        first_answer.family,
        first_answer.quality as first_quality,
        second_answer.quality as second_quality,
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
    family,
    case when is_same then 'agree' else 'differ' end as answers,
    count(*) as tasks,
    {{ to_number('count(*)') }} / sum({{ to_number('count(*)') }}) over (partition by family) as share_of_tasks,
    avg({{ to_number('first_quality') }}) as first_right,
    avg({{ to_number('second_quality') }}) as second_right
from pairs
group by family, case when is_same then 'agree' else 'differ' end
