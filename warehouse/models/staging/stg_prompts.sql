select
    task_id,
    prompt,
    prompt_sha256
from {{ source('raw', 'live_prompts') }}
