select
    task_id,
    family,
    model_id,
    {{ as_count('quality') }} as quality_bank,
    {{ as_number('cost_usd') }} as cost_usd,
    {{ as_count('input_tokens') }} as input_tokens,
    {{ as_count('output_tokens') }} as output_tokens
from {{ source('raw', 'pilot_bank') }}
