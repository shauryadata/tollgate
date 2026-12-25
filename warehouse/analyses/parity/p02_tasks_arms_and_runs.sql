-- P02. The dimensions hold the task list and the config: tasks per family and split, flagged tasks, arms, runs.
select
    'tasks' as what,
    family || '|' || split as part,
    count(*) as n
from {{ ref('dim_tasks') }}
group by family, split

union all

select
    'flagged tasks' as what,
    'all' as part,
    count(*) as n
from {{ ref('dim_tasks') }}
where is_flagged

union all

select
    'arms' as what,
    case when is_retired then 'retired' else 'on the menu' end as part,
    count(*) as n
from {{ ref('dim_arms') }}
group by is_retired

union all

select
    'runs' as what,
    gate as part,
    count(*) as n
from {{ ref('dim_runs') }}
group by gate
