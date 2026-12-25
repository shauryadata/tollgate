-- Question: What would a million requests a month cost, and how many would be right, under four ways to serve them?
-- Read it: A row is one way to serve the pooled workload, at list price. The first two send everything to one
-- arm. The best mix splits the traffic between two arms without looking at the task. The category plan sends
-- each category where the plan says. Both are drawn on all tasks. The plan is also fitted on them, so its row
-- is in sample: it describes these answers and is no forecast. The held-out numbers are in the reports.
with single_arms as (
    select
        case arm
            when 'opus-xhigh' then 1
            else 2
        end as place,
        'every request to ' || arm as way,
        list_cost_usd,
        quality_share
    from {{ ref('mart_arm_summary') }}
    where
        menu = 'wide'
        and workload = 'pooled'
        and arm in ('opus-xhigh', 'opus-med')
),

best_mix as (
    select
        3 as place,
        'the best mix of two arms at 25% of the cost of opus-xhigh' as way,
        budget_usd as list_cost_usd,
        best_mix_quality_share as quality_share
    from {{ ref('mart_best_mix_budgets') }}
    where
        menu = 'wide'
        and workload = 'pooled'
        and budget_share = 0.25
),

category_plan as (
    select
        4 as place,
        'the category plan at 25% of the cost of opus-xhigh, in sample' as way,
        sum(workload_share * list_cost_in_sample_usd) as list_cost_usd,
        sum(workload_share * quality_in_sample_share) as quality_share
    from {{ ref('mart_plan_in_use') }}
    where
        menu = 'wide'
        and budget_share = 0.25
),

ways as (
    select * from single_arms
    union all
    select * from best_mix
    union all
    select * from category_plan
)

select
    way,
    round(1000000 * list_cost_usd, 0) as usd_a_month,
    round(1000000 * quality_share, 0) as right_answers_a_month,
    round(1000000 * (first_value(list_cost_usd) over (order by place) - list_cost_usd), 0)
        as usd_less_than_opus_xhigh,
    round(1000000 * (first_value(quality_share) over (order by place) - quality_share), 0)
        as right_answers_fewer_than_opus_xhigh,
    round(100 * {{ ratio('list_cost_usd', 'first_value(list_cost_usd) over (order by place)') }}, 1)
        as percent_of_the_cost_of_opus_xhigh
from ways
order by place
