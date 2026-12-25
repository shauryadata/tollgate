-- Question: Does the cheap arm's own thinking length say when the dear arm is worth its price?
-- Read it: The tasks of a family are cut into ten groups of equal size by how many tokens `haiku-med` thought,
-- the shortest thinking first. A row is one group. Where the cheap arm thinks long, compare its share right with
-- the dear arm's: a wide gap there is where the money buys something.
with cheap as (
    select
        task_id,
        family,
        thinking_tokens,
        quality,
        list_cost_usd
    from {{ ref('fct_answers') }}
    where
        is_main
        and arm = 'haiku-med'
),

dear as (
    select
        task_id,
        quality,
        list_cost_usd
    from {{ ref('fct_answers') }}
    where
        is_main
        and arm = 'opus-xhigh'
),

grouped as (
    select
        cheap.family,
        cheap.thinking_tokens,
        cheap.quality as cheap_quality,
        cheap.list_cost_usd as cheap_cost_usd,
        dear.quality as dear_quality,
        dear.list_cost_usd as dear_cost_usd,
        -- Ties in the number of tokens are broken by the task's name, so the groups are the same on every run.
        ntile(10) over (partition by cheap.family order by cheap.thinking_tokens, cheap.task_id) as tenth
    from cheap
    inner join dear
        on cheap.task_id = dear.task_id
)

select
    family,
    tenth,
    count(*) as tasks,
    min(thinking_tokens) as fewest_thinking_tokens,
    max(thinking_tokens) as most_thinking_tokens,
    round(100 * avg({{ to_number('cheap_quality') }}), 1) as haiku_med_right_percent,
    round(100 * avg({{ to_number('dear_quality') }}), 1) as opus_xhigh_right_percent,
    round(100 * (avg({{ to_number('dear_quality') }}) - avg({{ to_number('cheap_quality') }})), 1) as gap_points,
    round(1000 * avg(cheap_cost_usd), 2) as haiku_med_usd_per_1000_tasks,
    round(1000 * avg(dear_cost_usd), 2) as opus_xhigh_usd_per_1000_tasks
from grouped
group by family, tenth
order by family, tenth
