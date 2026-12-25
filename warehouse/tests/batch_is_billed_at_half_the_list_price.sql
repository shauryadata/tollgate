-- An answer sent as a batch is billed at half its list price, and any other answer at the full price.
-- A row here is an answer whose bill does not follow the rule.
select
    answer_id,
    mode,
    list_cost_usd,
    billed_cost_usd,
    billed_share_of_list
from {{ ref('fct_answers') }}
where abs(billed_cost_usd - list_cost_usd * billed_share_of_list) > {{ var('cost_tolerance') }} * list_cost_usd
