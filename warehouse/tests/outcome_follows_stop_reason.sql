-- A refusal has the stop reason `refusal`, a cut-off answer has `max_tokens`, and no other answer has either.
select
    answer_id,
    outcome,
    stop_reason
from {{ ref('fct_answers') }}
where
    (outcome = 'refused') <> (stop_reason = 'refusal')
    or (outcome = 'truncated') <> (stop_reason = 'max_tokens')
