-- One task in use, with its category and what is known about it. The dimension of tasks is built from this.
with flags as (
    select
        task_id,
        count(*) as flags,
        {{ count_where("flag = 'found_from_answers'") }} as flags_from_answers
    from {{ ref('stg_flags') }}
    group by task_id
),

answer_only as (
    select
        task_id,
        prompt_sha256
    from {{ ref('stg_prompts') }}
    where prompt = 'answer_only'
)

select
    manifest.task_id,
    manifest.family,
    manifest.subset,
    manifest.family || ':' || manifest.subset as category,
    manifest.split,
    manifest.task_order,
    manifest.task_index,
    manifest.bank_prompt_sha256,
    answer_only.prompt_sha256 as answer_only_prompt_sha256,
    coalesce(flags.flags, 0) as flags,
    coalesce(flags.flags, 0) > 0 as is_flagged,
    coalesce(flags.flags_from_answers, 0) > 0 as is_flagged_from_answers
from {{ ref('stg_manifest') }} as manifest
left join flags
    on manifest.task_id = flags.task_id
left join answer_only
    on manifest.task_id = answer_only.task_id
