-- P17. What the token limit took in Gate 2B: the cut-off answers of the main tables, asked again with more room.
with first_answers as (
    select
        answers.arm,
        answers.family,
        answers.task_id,
        answers.is_cut_off
    from {{ ref('fct_answers') }} as answers
    inner join {{ ref('dim_arms') }} as arms
        on answers.arm = arms.arm
    where
        answers.is_main
        and arms.is_in_claude5
),

planned as (
    select
        family,
        count(distinct task_id) as tasks
    from first_answers
    group by family
),

asked_again as (
    select
        arm,
        task_id,
        quality,
        is_cut_off,
        output_tokens,
        list_cost_usd
    from {{ ref('fct_answers') }}
    where source_file = 'results/live/eval_token_limit.csv'
)

select
    first_answers.arm,
    first_answers.family,
    planned.tasks,
    {{ count_where('first_answers.is_cut_off') }} as cut_off,
    count(asked_again.task_id) as asked_again,
    cast(coalesce(sum(asked_again.quality), 0) as {{ count_type() }}) as right_with_more_room,
    {{ count_where('asked_again.is_cut_off') }} as still_cut_off,
    {{ ratio('coalesce(sum(asked_again.quality), 0)', 'planned.tasks') }} as quality_it_would_add,
    avg({{ to_number('asked_again.output_tokens') }}) as output_tokens_mean,
    coalesce(sum(asked_again.list_cost_usd), 0.0) as list_cost_usd
from first_answers
inner join planned
    on first_answers.family = planned.family
left join asked_again
    on
        first_answers.arm = asked_again.arm
        and first_answers.task_id = asked_again.task_id
        and first_answers.is_cut_off
group by first_answers.arm, first_answers.family, planned.tasks
