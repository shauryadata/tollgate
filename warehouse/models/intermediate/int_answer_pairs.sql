-- The first and the second answer of one arm to one task, side by side, for the noise tables.
-- `pilot` is Gate 2A: MMLU-Pro under the bank's prompt, runs p1 and p2.
-- `main` is Gates 2B and 2C: the answers that count, as `evaluation.noise` pairs them.
with pilot as (
    select *
    from {{ ref('int_answers') }}
    where
        family = 'mmlu_pro'
        and run in ('p1', 'p2')
        and status = 'succeeded'
),

main as (
    select *
    from {{ ref('int_answers') }}
    where
        is_counted
        and status = 'succeeded'
        and arm in (
            select menus.arm
            from {{ ref('seed_menus') }} as menus
            where menus.menu = 'wide'
        )
),

both_sets as (
    select
        'pilot' as answer_set,
        pilot.*
    from pilot
    union all
    select
        'main' as answer_set,
        main.*
    from main
)

select
    first_answers.answer_set,
    first_answers.task_id,
    first_answers.arm,
    first_answers.family,
    first_answers.answer_id as first_answer_id,
    second_answers.answer_id as second_answer_id,
    first_answers.quality as first_quality,
    second_answers.quality as second_quality,
    first_answers.parsed_answer as first_parsed_answer,
    second_answers.parsed_answer as second_parsed_answer
from both_sets as first_answers
inner join both_sets as second_answers
    on
        first_answers.answer_set = second_answers.answer_set
        and first_answers.task_id = second_answers.task_id
        and first_answers.arm = second_answers.arm
where
    first_answers.sample_index = 0
    and second_answers.sample_index = 1
