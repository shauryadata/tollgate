-- P15, first part. The same calibration questions of MMLU-Pro under the bank's prompt and under the answer-only
-- prompt: what an arm did under each, as means over its answers. Only questions asked under both count.
with answers as (
    select answers.*
    from {{ ref('fct_answers') }} as answers
    inner join {{ ref('dim_arms') }} as arms
        on answers.arm = arms.arm
    where
        answers.family = 'mmlu_pro'
        and answers.split = 'cal'
        and answers.run in ('p1', 'p2', 'b0', 'c0')
        and answers.status = 'succeeded'
        and arms.is_in_claude5
),

under_both as (
    select
        arm,
        task_id
    from answers
    group by arm, task_id
    having count(distinct prompt) = 2
)

select
    answers.arm,
    answers.prompt,
    count(*) as answers,
    avg({{ to_number('answers.quality') }}) as quality,
    avg(answers.list_cost_usd) as list_cost_usd,
    avg({{ to_number('answers.input_tokens') }}) as input_tokens,
    avg({{ to_number('answers.thinking_tokens') }}) as thinking_tokens,
    avg({{ to_number('answers.output_tokens - answers.thinking_tokens') }}) as visible_tokens,
    {{ share_columns(count_where('answers.has_thought'), 'count(*)', 'thought') }},
    {{ count_where('answers.is_refused') }} as refused,
    {{ count_where('answers.is_cut_off') }} as cut_off
from answers
inner join under_both
    on
        answers.arm = under_both.arm
        and answers.task_id = under_both.task_id
group by answers.arm, answers.prompt
