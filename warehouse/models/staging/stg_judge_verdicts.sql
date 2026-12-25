select
    answer as verdict_id,
    task_id,
    arm,
    run,
    grader as grader_verdict,
    {{ text_or_null('grader_letter') }} as grader_letter,
    judge as judge_verdict,
    {{ text_or_null('judge_letter') }} as judge_letter,
    {{ as_flag('contradicts_its_letter') }} as is_contradicting_its_letter,
    stop_reason,
    {{ as_count('input_tokens') }} as input_tokens,
    {{ as_count('output_tokens') }} as output_tokens,
    {{ as_number('billed_cost_usd') }} as billed_cost_usd
from {{ source('raw', 'judge_verdicts') }}
