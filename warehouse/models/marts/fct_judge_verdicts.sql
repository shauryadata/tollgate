-- One answer of the pilot that the judge read, with the grader's verdict beside the judge's.
select
    verdict_id,
    task_id,
    arm,
    run,
    grader_verdict,
    grader_letter,
    judge_verdict,
    judge_letter,
    -- The two agree if the grader says right and the judge says match, or the grader says anything else and the
    -- judge says no match.
    (grader_verdict = 'right' and judge_verdict = 'match')
    or (grader_verdict <> 'right' and judge_verdict = 'no_match') as has_same_verdict,
    is_contradicting_its_letter,
    stop_reason,
    input_tokens,
    output_tokens,
    billed_cost_usd
from {{ ref('stg_judge_verdicts') }}
