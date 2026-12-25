-- P12, first part. What the category plan gives on the tasks it was fitted on: quality and list cost per task.
-- In sample. A category counts with its share of the pooled workload.
select
    menu,
    budget_share,
    sum(quality_in_sample_share * workload_share) as quality_in_sample_share,
    sum(list_cost_in_sample_usd * workload_share) as list_cost_in_sample_usd
from {{ ref('mart_plan_in_use') }}
group by menu, budget_share
