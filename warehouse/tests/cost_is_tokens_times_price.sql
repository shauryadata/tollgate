-- The list cost of an answer is its input tokens times the input price plus its output tokens times the output
-- price. The files hold ten digits, so the two may differ by a billionth of the value and no more.
select
    answer_id,
    model,
    input_tokens,
    output_tokens,
    list_cost_usd,
    list_cost_from_tokens_usd
from {{ ref('fct_answers') }}
where
    list_cost_from_tokens_usd is null
    or abs(list_cost_usd - list_cost_from_tokens_usd) > {{ var('cost_tolerance') }} * list_cost_from_tokens_usd
