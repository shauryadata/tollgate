-- A day, a run, a family, a prompt, and an arm: how many answers came back, and how many were refused or cut off.
-- The run is part of the row because the reports count refusals by run. Group by day, prompt, and arm for the
-- picture of December 23.
select
    {{ to_text('sent_on') }} || '|' || run || '|' || family || '|' || prompt || '|' || arm as refusal_id,
    sent_on,
    run,
    gate,
    family,
    prompt,
    arm,
    count(*) as answers,
    {{ whole_sum('attempts') }} as requests,
    {{ count_where('is_refused') }} as refusals,
    {{ count_where('is_cut_off') }} as cut_offs,
    {{ count_where('is_refused and has_thought') }} as refusals_after_thinking,
    {{ count_where('has_thought') }} as answers_with_thinking,
    {{ ratio(count_where('is_refused'), 'count(*)') }} as refused_share,
    {{ wilson_low(to_number(count_where('is_refused')), to_number('count(*)')) }} as refused_low,
    {{ wilson_high(to_number(count_where('is_refused')), to_number('count(*)')) }} as refused_high
from {{ ref('fct_answers') }}
where status = 'succeeded'
group by sent_on, run, gate, family, prompt, arm
