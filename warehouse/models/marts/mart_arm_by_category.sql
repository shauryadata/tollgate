-- An arm of the wide menu in one category: how often it is right, and what it costs. This is
-- `evaluation.by_category`. The five arms of Gate 2B have the same rows here as in Gate 2B's table.
select
    category || '|' || arm as arm_category_id,
    category,
    family,
    arm,
    count(*) as tasks,
    {{ whole_sum('quality') }} as answers_right,
    {{ ratio('sum(quality)', 'count(*)') }} as quality_share,
    {{ wilson_low(to_number('sum(quality)'), to_number('count(*)')) }} as quality_low,
    {{ wilson_high(to_number('sum(quality)'), to_number('count(*)')) }} as quality_high,
    avg(list_cost_usd) as list_cost_usd
from {{ ref('int_main_answers') }}
where menu = 'wide'
group by category, family, arm
