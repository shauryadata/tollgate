select
    menu,
    {{ as_number('budget_share') }} as budget_share,
    category,
    arm,
    {{ as_number('share') }} as routed_share
from {{ source('raw', 'category_plan') }}
