{#
  Files of the same shape are staged by the same macro, so their casts are written once.
  Staging renames, turns an empty text into null, and casts. It decides nothing.
#}

{% macro staged_scores(relation) %}
select
    task_id,
    family,
    arm,
    run,
    {{ as_count('sample_index') }} as sample_index,
    prompt,
    {{ as_count('quality') }} as quality,
    {{ as_flag('parse_ok') }} as is_parsed,
    {{ text_or_null('parsed_answer') }} as parsed_answer,
    outcome,
    status,
    stop_reason,
    {{ as_count('attempts') }} as attempts,
    {{ as_count('input_tokens') }} as input_tokens,
    {{ as_count('output_tokens') }} as output_tokens,
    {{ as_count('thinking_tokens') }} as thinking_tokens,
    {{ as_number('list_cost_usd') }} as list_cost_usd,
    {{ as_number('billed_cost_usd') }} as billed_cost_usd,
    {{ as_number('first_text_seconds') }} as first_text_seconds,
    {{ as_number('total_seconds') }} as total_seconds,
    {{ as_moment('sent_at') }} as sent_at,
    _file as source_file,
    _row as source_row,
    _loaded_at as loaded_at
from {{ relation }}
{% endmacro %}

{% macro staged_spend(relation) %}
select
    run,
    chunk_id,
    arm,
    family,
    mode,
    {{ as_count('requests') }} as requests,
    {{ as_number('projected_usd') }} as projected_usd,
    {{ as_number('worst_case_usd') }} as worst_case_usd,
    {{ as_number('billed_usd') }} as billed_usd,
    basis,
    {{ as_moment('sent_at') }} as sent_at
from {{ relation }}
{% endmacro %}

{% macro staged_plans(relation) %}
select
    run,
    arm,
    family,
    {{ as_count('requests') }} as requests,
    {{ as_number('usd') }} as projected_usd,
    basis,
    {{ as_moment('time') }} as planned_at
from {{ relation }}
{% endmacro %}
