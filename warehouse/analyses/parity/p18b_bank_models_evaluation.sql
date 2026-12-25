-- P18, second part. The bank's five models on the evaluation tasks, with our grades, in each workload, as Gate 2B
-- has them beside the Claude arms. In the pooled workload a family weighs what it weighs in the bank. That weight
-- is read from the plan mart: a category's share of the pooled workload, summed over the family.
with family_shares as (
    select
        family,
        sum(workload_share) as family_share,
        sum(tasks) as family_tasks
    from {{ ref('mart_plan_in_use') }}
    where
        menu = 'claude5'
        and budget_share = (select max(budgets.budget_share) from {{ ref('mart_plan_in_use') }} as budgets)
    group by family
),

weights as (
    select
        'pooled' as workload,
        family,
        family_share * sum(family_tasks) over () / family_tasks as weight
    from family_shares
    union all
    select
        family as workload,
        family,
        1.0 as weight
    from family_shares
),

summed as (
    select
        weights.workload,
        answers.model_id,
        count(*) as tasks,
        sum(weights.weight) as weight_sum,
        sum(weights.weight * weights.weight) as weight_squares,
        sum(answers.quality_ours * weights.weight) as quality_weighted,
        sum(answers.cost_usd * weights.weight) as cost_weighted
    from {{ ref('fct_bank_answers') }} as answers
    inner join weights
        on answers.family = weights.family
    where answers.split = 'eval'
    group by weights.workload, answers.model_id
),

reference as (
    select
        workload,
        list_cost_usd
    from {{ ref('mart_arm_summary') }}
    where
        menu = 'claude5'
        and cost_share_of_reference = 1
)

select
    summed.workload,
    summed.model_id,
    summed.tasks,
    summed.weight_sum * summed.weight_sum / summed.weight_squares as effective_tasks,
    {{ weighted_share_columns(
        '(summed.quality_weighted / summed.weight_sum)',
        '(summed.weight_sum * summed.weight_sum / summed.weight_squares)',
        'quality'
    ) }},
    summed.cost_weighted / summed.tasks as cost_usd,
    summed.cost_weighted / summed.tasks / reference.list_cost_usd as cost_share_of_reference
from summed
inner join reference
    on summed.workload = reference.workload
