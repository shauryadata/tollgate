-- P10, second part. Refused answers in block 1 of Gate 2B, the bank's MMLU-Pro prompt, by subject and arm.
select
    tasks.subset,
    answers.arm,
    {{ count_where('answers.is_refused') }} as refused,
    count(*) as answers
from {{ ref('fct_answers') }} as answers
inner join {{ ref('dim_tasks') }} as tasks
    on answers.task_id = tasks.task_id
where
    answers.run = 'b1'
    and answers.family = 'mmlu_pro'
group by tasks.subset, answers.arm
