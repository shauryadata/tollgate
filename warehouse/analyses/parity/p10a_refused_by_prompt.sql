-- P10, first part. Refused answers before and after the change of prompt, as Gate 2B's report groups the runs.
with in_groups as (
    select
        refusals.arm,
        refusals.answers,
        refusals.refusals,
        case
            when refusals.family = 'mmlu_pro' and refusals.run in ('p1', 'p2')
                then 'MMLU-Pro, the bank''s prompt, Dec 22'
            when refusals.family = 'mmlu_pro' and refusals.run = 'b0'
                then 'MMLU-Pro, the bank''s prompt, Dec 23, calibration'
            when refusals.family = 'mmlu_pro' and refusals.run = 'b1'
                then 'MMLU-Pro, the bank''s prompt, Dec 23, block 1'
            when refusals.family = 'mmlu_pro' and refusals.run in ('cprobe', 'c0', 'c1', 'c2')
                then 'MMLU-Pro, the answer-only prompt'
            when refusals.family = 'livecodebench' and refusals.run = 'p1'
                then 'LiveCodeBench, Dec 22'
            when refusals.family = 'livecodebench' and refusals.run in ('b0', 'b1', 'cprobe', 'c0', 'c1', 'c2')
                then 'LiveCodeBench, from Dec 23 on'
        end as refusal_group
    from {{ ref('mart_refusals') }} as refusals
    inner join {{ ref('dim_arms') }} as arms
        on refusals.arm = arms.arm
    where arms.is_retired or arms.is_in_claude5
)

select
    refusal_group,
    arm,
    {{ share_columns(whole_sum('refusals'), whole_sum('answers'), 'refused') }}
from in_groups
where refusal_group is not null
group by refusal_group, arm
