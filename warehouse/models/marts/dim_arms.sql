-- One arm, with the prices of its model and the menus it is on.
with menus as (
    select
        arm,
        max(case when menu = 'claude5' then 1 else 0 end) = 1 as is_in_claude5,
        max(case when menu = 'wide' then 1 else 0 end) = 1 as is_in_wide
    from {{ ref('seed_menus') }}
    group by arm
)

select
    arms.arm,
    arms.model,
    arms.thinking,
    arms.effort,
    arms.position as arm_order,
    arms.retired_on,
    arms.retired_on is not null as is_retired,
    prices.input_usd_per_million,
    prices.output_usd_per_million,
    coalesce(menus.is_in_claude5, false) as is_in_claude5,
    coalesce(menus.is_in_wide, false) as is_in_wide
from {{ ref('seed_arms') }} as arms
inner join {{ ref('seed_prices') }} as prices
    on arms.model = prices.model
left join menus
    on arms.arm = menus.arm
