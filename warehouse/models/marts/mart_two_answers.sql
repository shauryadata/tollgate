-- An arm asked the same tasks twice: how often its two answers differ in right and wrong.
-- This is the run-to-run noise. `pilot` is Gate 2A's table, `main` is the table of Gates 2B and 2C.
select
    answer_set || '|' || family || '|' || arm as two_answers_id,
    answer_set,
    family,
    arm,
    count(*) as tasks,
    {{ count_where('first_quality <> second_quality') }} as tasks_changed,
    {{ ratio(count_where('first_quality <> second_quality'), 'count(*)') }} as changed_share,
    {{ wilson_low(to_number(count_where('first_quality <> second_quality')), to_number('count(*)')) }}
        as changed_low,
    {{ wilson_high(to_number(count_where('first_quality <> second_quality')), to_number('count(*)')) }}
        as changed_high,
    {{ count_where("coalesce(first_parsed_answer, '') <> coalesce(second_parsed_answer, '')") }}
        as tasks_answer_changed,
    {{ ratio('sum(first_quality)', 'count(*)') }} as first_quality_share,
    {{ ratio('sum(second_quality)', 'count(*)') }} as second_quality_share
from {{ ref('int_answer_pairs') }}
group by answer_set, family, arm
