-- Question: How often is a cheaper arm right where the dearest arm is wrong, and the other way round?
-- Read it: A row is one cheaper arm against `opus-xhigh`, in one family or in both. If the two middle counts are
-- close, the dear arm corrects about as many answers as it spoils, and its extra cost buys little.
with against_the_dearest as (
    select
        scope,
        first_arm as cheaper_arm,
        tasks,
        both_right,
        only_first_right as only_the_cheaper_right,
        only_second_right as only_opus_xhigh_right,
        neither_right
    from {{ ref('mart_arm_pairs') }}
    where second_arm = 'opus-xhigh'
)

select
    scope,
    cheaper_arm,
    tasks,
    both_right,
    only_the_cheaper_right,
    only_opus_xhigh_right,
    neither_right,
    only_opus_xhigh_right - only_the_cheaper_right as net_tasks_won_by_opus_xhigh,
    round(100 * {{ ratio('only_the_cheaper_right', 'only_the_cheaper_right + neither_right') }}, 1)
        as cheaper_right_percent_where_opus_xhigh_wrong,
    rank() over (partition by scope order by only_opus_xhigh_right - only_the_cheaper_right) as place_in_scope
from against_the_dearest
order by scope, place_in_scope, cheaper_arm
