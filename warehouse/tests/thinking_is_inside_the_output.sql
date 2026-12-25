-- Thinking tokens are part of the output tokens, so they are never more.
select
    answer_id,
    output_tokens,
    thinking_tokens
from {{ ref('fct_answers') }}
where thinking_tokens > output_tokens
