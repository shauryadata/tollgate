-- Question: Inside one model, what does a step up in effort cost for each right answer it adds?
-- Read it: A row is a step from one effort level to the next, in one workload, the best buy of the workload
-- first. An empty price means the step added no right answers on these tasks.
select
    workload,
    from_arm,
    to_arm,
    tasks,
    round(100 * quality_difference, 2) as added_points,
    tasks_better,
    tasks_worse,
    round(cost_ratio, 2) as times_the_cost,
    round(1000 * added_cost_usd, 2) as added_usd_per_1000_tasks,
    round(usd_per_extra_right_answer, 4) as usd_per_extra_right_answer,
    case
        when usd_per_extra_right_answer is not null
            then rank() over (partition by workload order by coalesce(usd_per_extra_right_answer, 1e9))
    end as place_in_workload
from {{ ref('mart_effort_steps') }}
where kind = 'step'
order by workload, coalesce(usd_per_extra_right_answer, 1e9), step_order
