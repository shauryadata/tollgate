select
    task_id,
    flag,
    rule as flag_rule
from {{ source('raw', 'live_flags') }}
