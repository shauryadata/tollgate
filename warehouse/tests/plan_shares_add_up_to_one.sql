-- The plan sends all of a category somewhere, to one arm or to two. A row here is a category of a plan whose two
-- largest shares do not add up to 1, so a third arm has some, or some is lost.
select
    plan_id,
    arms_used,
    main_arm_share,
    second_arm_share
from {{ ref('mart_plan_in_use') }}
where abs(main_arm_share + coalesce(second_arm_share, 0) - 1) > {{ var('cost_tolerance') }}
