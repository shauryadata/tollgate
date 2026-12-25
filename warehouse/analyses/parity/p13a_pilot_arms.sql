-- P13, first part. Gate 2A's table of arms: each family as a whole, then LiveCodeBench by difficulty.
-- An arm's quality is read from run p1, or from p3 for the arm that p1 leaves out.
with quality_run as (
    select
        arm,
        min(case run when 'p1' then 0 when 'p3' then 1 end) as place
    from {{ ref('fct_answers') }}
    where
        source_file = 'results/live/pilot_scores.csv'
        and run in ('p1', 'p3')
    group by arm
),

quality_answers as (
    select
        answers.*,
        tasks.subset
    from {{ ref('fct_answers') }} as answers
    inner join quality_run
        on
            answers.arm = quality_run.arm
            and case answers.run when 'p1' then 0 when 'p3' then 1 end = quality_run.place
    inner join {{ ref('dim_tasks') }} as tasks
        on answers.task_id = tasks.task_id
    where answers.source_file = 'results/live/pilot_scores.csv'
)

select
    arm,
    family,
    'all' as difficulty,
    run,
    {{ arm_row_columns() }}
from quality_answers
group by arm, family, run

union all

select
    arm,
    family,
    subset as difficulty,
    run,
    {{ arm_row_columns() }}
from quality_answers
where family = 'livecodebench'
group by arm, family, subset, run
