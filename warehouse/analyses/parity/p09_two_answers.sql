-- P09. Run-to-run noise: an arm asked the same tasks twice, in the pilot and in the main tables.
select
    answer_set,
    family,
    arm,
    tasks,
    tasks_changed as changed_count,
    tasks as changed_of,
    changed_share,
    changed_low,
    changed_high,
    {{ share_columns('tasks_answer_changed', 'tasks', 'letter_changed') }},
    first_quality_share,
    second_quality_share
from {{ ref('mart_two_answers') }}
