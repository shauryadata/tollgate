-- P15, second part. The answer-only prompt minus the bank's prompt, question by question. A question counts with
-- the mean of its answers under a prompt, so the pairs are questions and not answers.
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

per_question as (
    select
        arm,
        task_id,
        avg(case when prompt = 'answer_only' then {{ to_number('quality') }} end)
        - avg(case when prompt = 'bank' then {{ to_number('quality') }} end) as difference,
        sum(case when prompt = 'answer_only' then list_cost_usd end) as answer_only_cost_usd,
        sum(case when prompt = 'bank' then list_cost_usd end) as bank_cost_usd,
        {{ count_where("prompt = 'answer_only'") }} as answer_only_answers,
        {{ count_where("prompt = 'bank'") }} as bank_answers
    from answers
    group by arm, task_id
    having count(distinct prompt) = 2
),

paired as (
    select
        arm,
        count(*) as tasks,
        avg(difference) as difference,
        sum(difference * difference) as squares,
        {{ count_where('difference > 0') }} as better,
        {{ count_where('difference < 0') }} as worse,
        {{ ratio('sum(answer_only_cost_usd)', 'sum(answer_only_answers)') }}
        / {{ ratio('sum(bank_cost_usd)', 'sum(bank_answers)') }} as cost_ratio
    from per_question
    group by arm
)

select
    arm,
    tasks,
    difference,
    {{ paired_bound('difference', 'squares', 'tasks', 'low') }} as low,
    {{ paired_bound('difference', 'squares', 'tasks', 'high') }} as high,
    better,
    worse,
    cost_ratio
from paired
