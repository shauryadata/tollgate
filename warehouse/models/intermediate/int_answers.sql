-- Every graded answer of the three score files, with what the config and the task list say about it.
-- This model decides which answers count, and recomputes the cost from tokens and prices.
with scores as (
    select * from {{ ref('stg_pilot_scores') }}
    union all
    select * from {{ ref('stg_eval_scores') }}
    union all
    select * from {{ ref('stg_eval_token_limit') }}
),

wide_menu as (
    select arm
    from {{ ref('seed_menus') }}
    where menu = 'wide'
)

select
    scores.task_id || '|' || scores.arm || '|' || scores.run || '|' || {{ to_text('scores.sample_index') }}
        as answer_id,
    scores.task_id,
    scores.arm,
    scores.run,
    scores.sample_index,
    runs.gate,
    runs.mode,
    arms.model,
    scores.family,
    tasks.category,
    tasks.split,
    scores.prompt,
    scores.quality,
    scores.outcome,
    scores.status,
    scores.stop_reason,
    scores.outcome = 'refused' as is_refused,
    scores.outcome = 'truncated' as is_cut_off,
    scores.outcome = 'unparsed' as is_unreadable,
    coalesce(scores.thinking_tokens > 0, false) as has_thought,
    scores.is_parsed,
    scores.parsed_answer,
    scores.attempts,
    scores.input_tokens,
    scores.output_tokens,
    scores.thinking_tokens,
    scores.list_cost_usd,
    scores.billed_cost_usd,
    -- The list price again, from the tokens and the prices of the config. A test compares it with the file's.
    (
        scores.input_tokens * prices.input_usd_per_million
        + scores.output_tokens * prices.output_usd_per_million
    ) / 1000000 as list_cost_from_tokens_usd,
    modes.billed_share_of_list,
    scores.first_text_seconds,
    scores.total_seconds,
    scores.sent_at,
    {{ day_of('scores.sent_at') }} as sent_on,
    -- An answer counts if its run is one of the counted runs and its prompt is the one that counts in its family.
    -- An answer to the other wording is another experiment. This is `evaluation.load_answers`.
    coalesce(runs.counts and scores.prompt = families.counted_prompt, false) as is_counted,
    -- The main tables take the first answer to an evaluation task, from an arm of the wide menu.
    coalesce(
        runs.counts
        and scores.prompt = families.counted_prompt
        and tasks.split = 'eval'
        and scores.sample_index = 0
        and scores.status = 'succeeded'
        and wide_menu.arm is not null,
        false
    ) as is_main,
    scores.source_file,
    scores.source_row,
    scores.loaded_at
from scores
inner join {{ ref('seed_runs') }} as runs
    on scores.run = runs.run
inner join {{ ref('seed_arms') }} as arms
    on scores.arm = arms.arm
inner join {{ ref('seed_prices') }} as prices
    on arms.model = prices.model
inner join {{ ref('seed_modes') }} as modes
    on runs.mode = modes.mode
inner join {{ ref('seed_families') }} as families
    on scores.family = families.family
inner join {{ ref('int_tasks') }} as tasks
    on scores.task_id = tasks.task_id
left join wide_menu
    on scores.arm = wide_menu.arm
