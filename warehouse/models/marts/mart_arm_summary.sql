-- An arm in a workload on a menu: how often it is right, what it costs, how much it thinks, and how often it is
-- refused or cut off. All arms of a menu are compared on the same tasks. This is `effort.arms_table`.
with answers as (
    select
        answers.menu,
        weights.workload,
        answers.arm,
        answers.quality,
        answers.list_cost_usd,
        answers.billed_cost_usd,
        answers.input_tokens,
        answers.output_tokens,
        answers.thinking_tokens,
        answers.has_thought,
        answers.is_refused,
        answers.is_cut_off,
        answers.is_unreadable,
        weights.weight
    from {{ ref('int_main_answers') }} as answers
    inner join {{ ref('int_task_weights') }} as weights
        on
            answers.menu = weights.menu
            and answers.task_id = weights.task_id
),

summed as (
    select
        menu,
        workload,
        arm,
        count(*) as tasks,
        {{ whole_sum('quality') }} as answers_right,
        {{ count_where('is_refused') }} as refusals,
        {{ count_where('is_cut_off') }} as cut_offs,
        {{ count_where('is_unreadable') }} as unreadable_answers,
        sum(weight) as weight_sum,
        sum(weight * weight) as weight_squares,
        sum(quality * weight) as quality_weighted,
        sum(list_cost_usd * weight) as list_cost_weighted,
        -- A mean of tokens is over the answers that report a count. A refusal reports no thinking tokens.
        sum(billed_cost_usd * weight) / sum(case when billed_cost_usd is not null then weight end) as billed_cost_usd,
        sum(input_tokens * weight) / sum(case when input_tokens is not null then weight end) as input_tokens,
        sum(output_tokens * weight) / sum(case when output_tokens is not null then weight end) as output_tokens,
        sum(thinking_tokens * weight) / sum(case when thinking_tokens is not null then weight end) as thinking_tokens,
        sum(case when has_thought then weight else 0 end) as thought_weighted,
        sum(case when is_refused then weight else 0 end) as refused_weighted,
        sum(case when is_cut_off then weight else 0 end) as cut_off_weighted,
        sum(case when is_unreadable then weight else 0 end) as unreadable_weighted
    from answers
    group by menu, workload, arm
),

shares as (
    select
        summed.*,
        -- With unequal weights a table counts as fewer tasks: (sum of weights)^2 / sum of squared weights.
        summed.weight_sum * summed.weight_sum / summed.weight_squares as effective_tasks,
        summed.quality_weighted / summed.weight_sum as quality_share,
        summed.list_cost_weighted / summed.tasks as list_cost_usd
    from summed
),

reference as (
    select
        shares.menu,
        shares.workload,
        shares.list_cost_usd
    from shares
    inner join {{ ref('seed_menus') }} as menus
        on
            shares.menu = menus.menu
            and shares.arm = menus.arm
    where menus.is_reference
)

select
    shares.menu || '|' || shares.workload || '|' || shares.arm as arm_summary_id,
    shares.menu,
    shares.workload,
    shares.arm,
    shares.tasks,
    shares.effective_tasks,
    shares.answers_right,
    shares.quality_share,
    {{ wilson_low('shares.quality_share * shares.effective_tasks', 'shares.effective_tasks') }} as quality_low,
    {{ wilson_high('shares.quality_share * shares.effective_tasks', 'shares.effective_tasks') }} as quality_high,
    shares.list_cost_usd,
    shares.list_cost_usd / reference.list_cost_usd as cost_share_of_reference,
    shares.billed_cost_usd,
    shares.input_tokens,
    shares.output_tokens,
    shares.thinking_tokens,
    shares.thought_weighted / shares.weight_sum as thought_share,
    shares.refusals,
    shares.refused_weighted / shares.weight_sum as refused_share,
    shares.cut_offs,
    shares.cut_off_weighted / shares.weight_sum as cut_off_share,
    shares.unreadable_answers,
    shares.unreadable_weighted / shares.weight_sum as unreadable_share
from shares
inner join reference
    on
        shares.menu = reference.menu
        and shares.workload = reference.workload
