-- P19, first part. Our graders on the bank's stored answers to every task in use: how many were graded,
-- how many were cut off, and how many get the same score as the bank's when a cut-off answer scores 0.
select
    family,
    'all' as split,
    count(distinct task_id) as tasks,
    count(*) as cells,
    {{ count_where('is_cut_off') }} as cut_off_cells,
    {{ count_where('is_cut_off and quality_bank = 1') }} as cut_off_scored_1_by_the_bank,
    {{ count_where('has_same_score') }} as agree_with_the_cut_off_rule,
    {{ ratio(count_where('has_same_score'), 'count(*)') }} as agreement_with_the_cut_off_rule
from {{ ref('fct_bank_answers') }}
group by family

union all

select
    family,
    split,
    count(distinct task_id) as tasks,
    count(*) as cells,
    {{ count_where('is_cut_off') }} as cut_off_cells,
    {{ count_where('is_cut_off and quality_bank = 1') }} as cut_off_scored_1_by_the_bank,
    {{ count_where('has_same_score') }} as agree_with_the_cut_off_rule,
    {{ ratio(count_where('has_same_score'), 'count(*)') }} as agreement_with_the_cut_off_rule
from {{ ref('fct_bank_answers') }}
group by family, split
