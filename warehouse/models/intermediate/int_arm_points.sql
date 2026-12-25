-- One arm of a menu in a workload as a point: its mean list cost and its share of right answers, on all tasks.
-- The best mix is drawn through these points.
select
    answers.menu,
    weights.workload,
    answers.arm,
    count(*) as tasks,
    sum(answers.list_cost_usd * weights.weight) / count(*) as list_cost_usd,
    sum(answers.quality * weights.weight) / count(*) as quality_share
from {{ ref('int_main_answers') }} as answers
inner join {{ ref('int_task_weights') }} as weights
    on
        answers.menu = weights.menu
        and answers.task_id = weights.task_id
group by answers.menu, weights.workload, answers.arm
