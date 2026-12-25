-- P18, first part. The bank's five models on the calibration tasks, with the bank's own scores, as Gate 2A has
-- them: each family as a whole, then LiveCodeBench by difficulty.
with bank_answers as (
    select
        answers.model_id,
        answers.family,
        tasks.subset,
        answers.quality_bank,
        answers.cost_usd,
        answers.output_tokens
    from {{ ref('fct_bank_answers') }} as answers
    inner join {{ ref('dim_tasks') }} as tasks
        on answers.task_id = tasks.task_id
    where answers.split = 'cal'
)

select
    model_id,
    family,
    'all' as difficulty,
    count(*) as tasks,
    {{ share_columns(whole_sum('quality_bank'), 'count(*)', 'quality') }},
    {{ mean_columns('cost_usd', 'cost_usd') }},
    {{ mean_columns('output_tokens', 'output_tokens') }}
from bank_answers
group by model_id, family

union all

select
    model_id,
    family,
    subset as difficulty,
    count(*) as tasks,
    {{ share_columns(whole_sum('quality_bank'), 'count(*)', 'quality') }},
    {{ mean_columns('cost_usd', 'cost_usd') }},
    {{ mean_columns('output_tokens', 'output_tokens') }}
from bank_answers
where family = 'livecodebench'
group by model_id, family, subset
