-- P19, second part. Gate 2A's table of the graders: how many stored multiple-choice answers of the bank were
-- graded, and on how many tasks. The rest of that table cannot be rebuilt from the files in git, and the report
-- of this gate says why.
select
    family,
    count(distinct task_id) as tasks,
    count(*) as cells
from {{ ref('fct_bank_answers') }}
where family = 'mmlu_pro'
group by family
