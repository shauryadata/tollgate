-- A refusal and a cut-off answer score 0, and so does every other answer that is not `correct`.
select
    answer_id,
    outcome,
    quality
from {{ ref('fct_answers') }}
where
    (outcome = 'correct' and quality <> 1)
    or (outcome <> 'correct' and quality <> 0)
