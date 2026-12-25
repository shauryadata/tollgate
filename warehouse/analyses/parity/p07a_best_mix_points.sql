-- P07, first part. The corners of the upper envelope of the single arms, on all tasks.
select
    menu,
    workload,
    arm,
    point_order,
    list_cost_usd,
    quality_share
from {{ ref('mart_best_mix_points') }}
