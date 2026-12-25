-- P20. The judge check: the grader's verdict against the judge's, on 600 answers of the pilot.
select
    grader_verdict,
    judge_verdict,
    count(*) as answers
from {{ ref('fct_judge_verdicts') }}
group by grader_verdict, judge_verdict
