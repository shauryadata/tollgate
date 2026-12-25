-- P08. Two arms on the same tasks: both right, only one, or neither.
select
    scope,
    first_arm,
    second_arm,
    tasks,
    both_right,
    only_first_right,
    only_second_right,
    neither_right
from {{ ref('mart_arm_pairs') }}
