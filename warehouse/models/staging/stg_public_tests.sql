select
    task_id,
    arm,
    run,
    {{ as_count('sample_index') }} as sample_index,
    {{ as_count('public_tests') }} as public_tests,
    {{ as_flag('ran') }} as has_run,
    {{ as_flag('all_passed') }} as has_passed_all,
    {{ as_count('tests_passed') }} as tests_passed,
    {{ as_number('share_passed') }} as passed_share,
    {{ as_flag('timed_out') }} as has_timed_out
from {{ source('raw', 'public_tests') }}
