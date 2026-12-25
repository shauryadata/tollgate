select
    task_id,
    family,
    subset,
    split,
    {{ as_count('"order"') }} as task_order,
    -- The harness names a task in a request by its row in this file, counted from 0.
    _row - 1 as task_index,
    prompt_sha256 as bank_prompt_sha256
from {{ source('raw', 'live_manifest') }}
