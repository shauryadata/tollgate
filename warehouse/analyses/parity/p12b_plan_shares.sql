-- P12, second part. Where the category plan sends each category.
select
    menu,
    budget_share,
    category,
    arms_used,
    main_arm,
    main_arm_share,
    second_arm,
    second_arm_share
from {{ ref('mart_plan_in_use') }}
