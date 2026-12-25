{{ config(materialized='incremental', unique_key='answer_id', on_schema_change='fail') }}

-- One graded answer. Built incrementally: a build takes only the rows that the loader brought after the newest row
-- that is already here, and a row that comes again replaces the one with its key.
select
    answer_id,
    task_id,
    arm,
    run,
    sample_index,
    gate,
    mode,
    model,
    family,
    category,
    split,
    prompt,
    quality,
    outcome,
    status,
    stop_reason,
    is_refused,
    is_cut_off,
    is_unreadable,
    has_thought,
    is_parsed,
    parsed_answer,
    attempts,
    input_tokens,
    output_tokens,
    thinking_tokens,
    list_cost_usd,
    billed_cost_usd,
    list_cost_from_tokens_usd,
    billed_share_of_list,
    first_text_seconds,
    total_seconds,
    sent_at,
    sent_on,
    is_counted,
    is_main,
    source_file,
    source_row,
    loaded_at
from {{ ref('int_answers') }}
{% if is_incremental() %}
    where loaded_at > (select max(already_here.loaded_at) from {{ this }} as already_here)
{% endif %}
