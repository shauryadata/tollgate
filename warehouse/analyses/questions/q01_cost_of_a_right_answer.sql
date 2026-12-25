-- Question: What does one right answer cost at list price, by arm and category?
-- Read it: A row is a category. Each arm's column is dollars per 1,000 right answers. The last two columns name
-- the arm that gets a right answer for the least money there, and how many times dearer the reference arm is.
with per_arm as (
    select
        category,
        family,
        arm,
        tasks,
        -- The mean cost per task times the tasks is what all answers cost. Divide by the right ones.
        {{ ratio('tasks * list_cost_usd', 'answers_right') }} * 1000 as usd_per_1000_right
    from {{ ref('mart_arm_by_category') }}
),

ranked as (
    select
        per_arm.*,
        row_number() over (
            partition by per_arm.category
            order by per_arm.usd_per_1000_right, per_arm.arm
        ) as place
    from per_arm
)

select
    category,
    max(tasks) as tasks,
    round(max(case when arm = 'haiku-med' then usd_per_1000_right end), 2) as haiku_med,
    round(max(case when arm = 'haiku-high' then usd_per_1000_right end), 2) as haiku_high,
    round(max(case when arm = 'sonnet-low' then usd_per_1000_right end), 2) as sonnet_low,
    round(max(case when arm = 'sonnet-med' then usd_per_1000_right end), 2) as sonnet_med,
    round(max(case when arm = 'opus-low' then usd_per_1000_right end), 2) as opus_low,
    round(max(case when arm = 'opus-med' then usd_per_1000_right end), 2) as opus_med,
    round(max(case when arm = 'opus-xhigh' then usd_per_1000_right end), 2) as opus_xhigh,
    max(case when place = 1 then arm end) as cheapest_arm,
    round(
        max(case when arm = 'opus-xhigh' then usd_per_1000_right end)
        / max(case when place = 1 then usd_per_1000_right end),
        1
    ) as opus_xhigh_times_dearer
from ranked
group by category, family
order by family, category
