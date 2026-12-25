-- The quality of the best mix of single arms at each budget, on all tasks. This is `legacy.q_at_cost`.
-- A budget is a share of the mean list cost of the reference arm. Between two corners the mix sends part of the
-- traffic to the cheaper arm and the rest to the dearer one. After the last corner more budget buys nothing.
with reference as (
    select
        points.menu,
        points.workload,
        points.list_cost_usd as reference_cost_usd
    from {{ ref('int_arm_points') }} as points
    inner join {{ ref('seed_menus') }} as menus
        on
            points.menu = menus.menu
            and points.arm = menus.arm
    where menus.is_reference
),

budgets as (
    select
        reference.menu,
        reference.workload,
        budgets.budget_share,
        budgets.budget_share * reference.reference_cost_usd as budget_usd,
        -- The corners are rounded to 12 decimals. To find its place the budget is rounded the same way, so a
        -- budget that is a corner on paper is that corner, whatever the last bit of a sum of costs says.
        round(budgets.budget_share * reference.reference_cost_usd, 12) as budget_on_the_grid_usd
    from reference
    cross join {{ ref('seed_budgets') }} as budgets
),

segments as (
    select
        menu,
        workload,
        arm as cheaper_arm,
        list_cost_usd as cheaper_cost_usd,
        quality_share as cheaper_quality_share,
        lead(arm) over (partition by menu, workload order by point_order) as dearer_arm,
        lead(list_cost_usd) over (partition by menu, workload order by point_order) as dearer_cost_usd,
        lead(quality_share) over (partition by menu, workload order by point_order) as dearer_quality_share
    from {{ ref('mart_best_mix_points') }}
)

select
    budgets.menu || '|' || budgets.workload || '|' || {{ to_text('budgets.budget_share') }} as best_mix_budget_id,
    budgets.menu,
    budgets.workload,
    budgets.budget_share,
    budgets.budget_usd,
    -- Empty if the budget is below the cheapest arm, so no mix fits it.
    case
        when segments.cheaper_arm is null then null
        when segments.dearer_arm is null then segments.cheaper_quality_share
        else
            (segments.dearer_quality_share - segments.cheaper_quality_share)
            / (segments.dearer_cost_usd - segments.cheaper_cost_usd)
            * (budgets.budget_usd - segments.cheaper_cost_usd)
            + segments.cheaper_quality_share
    end as best_mix_quality_share,
    segments.cheaper_arm,
    segments.dearer_arm,
    case
        when segments.dearer_arm is not null
            then
                (budgets.budget_on_the_grid_usd - segments.cheaper_cost_usd)
                / (segments.dearer_cost_usd - segments.cheaper_cost_usd)
    end as dearer_arm_traffic_share
from budgets
left join segments
    on
        budgets.menu = segments.menu
        and budgets.workload = segments.workload
        and budgets.budget_on_the_grid_usd >= segments.cheaper_cost_usd
        and (segments.dearer_cost_usd is null or budgets.budget_on_the_grid_usd < segments.dearer_cost_usd)
