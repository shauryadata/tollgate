-- Question: In which categories does Opus at its highest effort buy the most right answers per dollar over Haiku?
-- Read it: A row is a category, the best buy first. The dollars are what one more right answer costs when a task
-- goes to `opus-xhigh` and not to `haiku-med`. An empty price means Opus is not more often right there.
with arms as (
    select
        category,
        tasks,
        arm,
        quality_share,
        list_cost_usd
    from {{ ref('mart_arm_by_category') }}
    where arm in ('haiku-med', 'opus-xhigh')
),

compared as (
    select
        haiku.category,
        haiku.tasks,
        haiku.quality_share as haiku_quality_share,
        opus.quality_share as opus_quality_share,
        opus.quality_share - haiku.quality_share as added_quality_share,
        opus.list_cost_usd - haiku.list_cost_usd as added_cost_usd
    from arms as haiku
    inner join arms as opus
        on haiku.category = opus.category
    where
        haiku.arm = 'haiku-med'
        and opus.arm = 'opus-xhigh'
),

priced as (
    select
        compared.*,
        case
            when compared.added_quality_share > 0
                then compared.added_cost_usd / compared.added_quality_share
        end as usd_per_extra_right_answer
    from compared
)

select
    case
        when usd_per_extra_right_answer is not null
            then rank() over (order by coalesce(usd_per_extra_right_answer, 1e9))
    end as place,
    category,
    tasks,
    round(100 * haiku_quality_share, 1) as haiku_med_right_percent,
    round(100 * opus_quality_share, 1) as opus_xhigh_right_percent,
    round(100 * added_quality_share, 1) as added_points,
    round(1000 * added_cost_usd, 2) as added_usd_per_1000_tasks,
    round(usd_per_extra_right_answer, 4) as usd_per_extra_right_answer
from priced
order by coalesce(usd_per_extra_right_answer, 1e9), category
