select
    task_id,
    model_id,
    {{ as_count('quality_ours') }} as quality_ours,
    {{ as_count('quality_bank') }} as quality_bank,
    {{ as_flag('cut_off') }} as is_cut_off,
    {{ as_number('cost_usd') }} as cost_usd,
    {{ as_flag('cost_filled') }} as is_cost_filled,
    {{ as_count('input_tokens') }} as input_tokens,
    {{ as_count('output_tokens') }} as output_tokens
from {{ source('raw', 'bank_scores') }}
