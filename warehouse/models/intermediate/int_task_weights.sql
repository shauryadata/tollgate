-- The weight of each task of the main tables in each workload. This is `routing.weights`.
-- In a workload of one family every task weighs 1. In the pooled workload a family weighs what it weighs in the
-- bank, so a task of family f weighs (size of f / size of both) * (tasks in the table / tasks of f in the table).
-- The weights of a table add up to its number of tasks.
with tasks as (
    select distinct
        menu,
        task_id,
        family,
        category
    from {{ ref('int_main_answers') }}
),

in_workload as (
    select
        tasks.menu,
        workloads.workload,
        tasks.task_id,
        tasks.family,
        tasks.category
    from tasks
    inner join {{ ref('seed_workload_families') }} as workloads
        on tasks.family = workloads.family
),

bank_shares as (
    select
        workloads.workload,
        workloads.family,
        {{ to_number('families.tasks_in_bank') }}
        / sum({{ to_number('families.tasks_in_bank') }}) over (partition by workloads.workload) as bank_share
    from {{ ref('seed_workload_families') }} as workloads
    inner join {{ ref('seed_families') }} as families
        on workloads.family = families.family
),

family_counts as (
    select
        menu,
        workload,
        family,
        count(*) as family_tasks
    from in_workload
    group by menu, workload, family
),

table_counts as (
    select
        menu,
        workload,
        count(*) as table_tasks
    from in_workload
    group by menu, workload
)

select
    in_workload.menu,
    in_workload.workload,
    in_workload.task_id,
    in_workload.family,
    in_workload.category,
    table_counts.table_tasks,
    bank_shares.bank_share * table_counts.table_tasks / family_counts.family_tasks as weight
from in_workload
inner join bank_shares
    on
        in_workload.workload = bank_shares.workload
        and in_workload.family = bank_shares.family
inner join family_counts
    on
        in_workload.menu = family_counts.menu
        and in_workload.workload = family_counts.workload
        and in_workload.family = family_counts.family
inner join table_counts
    on
        in_workload.menu = table_counts.menu
        and in_workload.workload = table_counts.workload
