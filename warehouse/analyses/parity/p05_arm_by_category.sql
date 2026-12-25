-- P05. Quality and list cost by category. Gate 2C's table has seven arms and Gate 2B's has five of them.
select
    'effort' as results_file,
    category,
    arm,
    tasks,
    answers_right,
    quality_share,
    quality_low,
    quality_high,
    list_cost_usd
from {{ ref('mart_arm_by_category') }}

union all

select
    'evaluation' as results_file,
    by_category.category,
    by_category.arm,
    by_category.tasks,
    by_category.answers_right,
    by_category.quality_share,
    by_category.quality_low,
    by_category.quality_high,
    by_category.list_cost_usd
from {{ ref('mart_arm_by_category') }} as by_category
inner join {{ ref('dim_arms') }} as arms
    on by_category.arm = arms.arm
where arms.is_in_claude5
