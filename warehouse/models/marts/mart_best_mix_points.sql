-- The corners of the upper envelope of the single arms of a menu, in a workload, on all tasks.
-- Any mix of two neighbouring corners lies on the envelope, and no mix of single arms lies above it.
-- This is `legacy.upper_envelope`. It describes the answers that exist. It is not a held-out result.
with points as (
    select
        menu,
        workload,
        arm,
        round(list_cost_usd, 12) as list_cost_usd,
        round(quality_share, 12) as quality_share
    from {{ ref('int_arm_points') }}
),

-- A point is beaten if another one costs no more and is no worse. Of two equal points the first by name stays.
unbeaten as (
    select points.*
    from points
    where not exists (
        select 1
        from points as other
        where
            other.menu = points.menu
            and other.workload = points.workload
            and other.arm <> points.arm
            and other.list_cost_usd <= points.list_cost_usd
            and other.quality_share >= points.quality_share
            and (
                other.list_cost_usd < points.list_cost_usd
                or other.quality_share > points.quality_share
                or other.arm < points.arm
            )
    )
),

-- A point on or under the line between a cheaper and a dearer point is not a corner.
under_a_line as (
    select distinct
        middle.menu,
        middle.workload,
        middle.arm
    from unbeaten as middle
    inner join unbeaten as cheaper
        on
            middle.menu = cheaper.menu
            and middle.workload = cheaper.workload
            and middle.list_cost_usd > cheaper.list_cost_usd
    inner join unbeaten as dearer
        on
            middle.menu = dearer.menu
            and middle.workload = dearer.workload
            and middle.list_cost_usd < dearer.list_cost_usd
    where
        (middle.quality_share - cheaper.quality_share) * (dearer.list_cost_usd - cheaper.list_cost_usd)
        <= (dearer.quality_share - cheaper.quality_share) * (middle.list_cost_usd - cheaper.list_cost_usd)
)

select
    unbeaten.menu || '|' || unbeaten.workload || '|' || unbeaten.arm as best_mix_point_id,
    unbeaten.menu,
    unbeaten.workload,
    unbeaten.arm,
    row_number() over (
        partition by unbeaten.menu, unbeaten.workload
        order by unbeaten.list_cost_usd
    ) as point_order,
    unbeaten.list_cost_usd,
    unbeaten.quality_share
from unbeaten
left join under_a_line
    on
        unbeaten.menu = under_a_line.menu
        and unbeaten.workload = under_a_line.workload
        and unbeaten.arm = under_a_line.arm
where under_a_line.arm is null
