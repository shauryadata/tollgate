-- P13, second part. Every arm of Gate 2A on only the tasks that the extra arm answered. The extra arm is the one
-- that run p1 leaves out, so its quality is read from p3.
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
        quality_run.place
    from {{ ref('fct_answers') }} as answers
    inner join quality_run
        on
            answers.arm = quality_run.arm
            and case answers.run when 'p1' then 0 when 'p3' then 1 end = quality_run.place
    where answers.source_file = 'results/live/pilot_scores.csv'
),

tasks_of_the_extra_arm as (
    select distinct task_id
    from quality_answers
    where place = 1
)

select
    quality_answers.arm,
    quality_answers.family,
    {{ arm_row_columns() }}
from quality_answers
inner join tasks_of_the_extra_arm
    on quality_answers.task_id = tasks_of_the_extra_arm.task_id
group by quality_answers.arm, quality_answers.family
