-- One stored answer of a model of the bank to a task in use, with our grade and the bank's.
select
    scores.task_id || '|' || scores.model_id as bank_answer_id,
    scores.task_id,
    scores.model_id,
    tasks.family,
    tasks.category,
    tasks.split,
    scores.quality_ours,
    scores.quality_bank,
    scores.quality_ours = scores.quality_bank as has_same_score,
    scores.is_cut_off,
    scores.cost_usd,
    scores.is_cost_filled,
    scores.input_tokens,
    scores.output_tokens
from {{ ref('stg_bank_scores') }} as scores
inner join {{ ref('int_tasks') }} as tasks
    on scores.task_id = tasks.task_id
