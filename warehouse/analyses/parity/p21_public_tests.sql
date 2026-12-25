-- P21. The public tests on the probes' code, by arm and run.
select
    arm,
    run,
    count(*) as answers,
    {{ count_where('has_run') }} as were_run,
    {{ count_where('has_passed_all') }} as passed_every_public_test,
    {{ count_where('has_timed_out') }} as hit_the_time_limit,
    avg(passed_share) as passed_share_mean
from {{ ref('fct_public_test_runs') }}
group by arm, run
