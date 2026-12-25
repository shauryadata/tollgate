-- Question: How often is each model right on the main tasks, and what did its answers cost at list price?
-- Read it: A row is a model. The fact knows only the arm, and the dimension of arms knows the arm's model, so
-- the two are joined on the arm.
select
    arms.model,
    count(*) as answers,
    round(100 * avg({{ to_number('answers.quality') }}), 1) as right_percent,
    round(sum(answers.list_cost_usd), 2) as list_cost_usd
from {{ ref('fct_answers') }} as answers
inner join {{ ref('dim_arms') }} as arms
    on answers.arm = arms.arm
where answers.is_main
group by arms.model
order by list_cost_usd
