-- P07, second part. The quality of the best mix of single arms at each budget, on all tasks.
select
    menu,
    workload,
    budget_share,
    budget_usd,
    best_mix_quality_share
from {{ ref('mart_best_mix_budgets') }}
