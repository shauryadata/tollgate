-- One arm of one menu.
select
    menu || '|' || arm as menu_arm_id,
    menu,
    arm,
    position as arm_order,
    is_reference
from {{ ref('seed_menus') }}
