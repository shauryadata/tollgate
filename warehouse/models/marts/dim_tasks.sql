-- One task in use.
select
    task_id,
    family,
    subset,
    category,
    split,
    task_order,
    task_index,
    bank_prompt_sha256,
    answer_only_prompt_sha256,
    flags,
    is_flagged,
    is_flagged_from_answers
from {{ ref('int_tasks') }}
