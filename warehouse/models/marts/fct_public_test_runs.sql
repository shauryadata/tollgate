-- The code of one probe answer, run on the public tests that come with its task. A signal, never a grade.
select
    task_id || '|' || arm || '|' || run || '|' || {{ to_text('sample_index') }} as answer_id,
    task_id,
    arm,
    run,
    sample_index,
    public_tests,
    has_run,
    has_passed_all,
    tests_passed,
    passed_share,
    has_timed_out
from {{ ref('stg_public_tests') }}
