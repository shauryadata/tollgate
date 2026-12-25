# Ten questions of someone who pays the bill

Each question is one SQL query on the marts of the warehouse. This page is written by
`python -m tollgate.warehouse.questions` from `results/warehouse/questions.json`. Do not edit it by hand.

Every dollar is a list price of the answers that Gates 2A, 2B and 2C collected. A table describes those
answers. It is not a forecast, and no table here is a held-out result. The held-out results are in
`docs/gates/GATE-2B-REPORT.md` and `docs/gates/GATE-2C-REPORT.md`.

To run a query yourself, build the warehouse with `make warehouse`, open the prompt with
`make warehouse-sql`, and paste the query with a semicolon after it.

1. [What does one right answer cost at list price, by arm and category?](#1)
2. [In which categories does Opus at its highest effort buy the most right answers per dollar over Haiku?](#2)
3. [How often is a cheaper arm right where the dearest arm is wrong, and the other way round?](#3)
4. [Which tasks does every arm get wrong, and how many of them carry a flag?](#4)
5. [On which day, and under which prompt, did the models refuse to answer?](#5)
6. [How close was the projection made before each run to the bill?](#6)
7. [How did each gate's spend run up against its cap, day by day?](#7)
8. [What would a million requests a month cost, and how many would be right, under four ways to serve them?](#8)
9. [Does the cheap arm's own thinking length say when the dear arm is worth its price?](#9)
10. [Inside one model, what does a step up in effort cost for each right answer it adds?](#10)

## <a id="1"></a>1. What does one right answer cost at list price, by arm and category?

A row is a category. Each arm's column is dollars per 1,000 right answers. The last two columns name the arm that gets a right answer for the least money there, and how many times dearer the reference arm is.

The query is `warehouse/analyses/questions/q01_cost_of_a_right_answer.sql`.

```sql
with per_arm as (
    select
        category,
        family,
        arm,
        tasks,
        -- The mean cost per task times the tasks is what all answers cost. Divide by the right ones.
        (cast(tasks * list_cost_usd as double) / nullif(cast(answers_right as double), 0)) * 1000 as usd_per_1000_right
    from marts.mart_arm_by_category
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
```

| category | tasks | haiku_med | haiku_high | sonnet_low | sonnet_med | opus_low | opus_med | opus_xhigh | cheapest_arm | opus_xhigh_times_dearer |
|---|---|---|---|---|---|---|---|---|---|---|
| livecodebench:easy | 294 | 0.18 | 0.2 | 2.96 | 3.02 | 6.4 | 6.44 | 6.86 | haiku-med | 37.4 |
| livecodebench:hard | 315 | 2.95 | 3.58 | 12.86 | 14 | 26.33 | 26.98 | 34.11 | haiku-med | 11.6 |
| livecodebench:medium | 358 | 0.72 | 0.92 | 5.72 | 5.95 | 13.28 | 13.3 | 14.56 | haiku-med | 20.1 |
| mmlu_pro:biology | 238 | 0.1 | 0.12 | 0.99 | 1.15 | 2.27 | 2.33 | 2.97 | haiku-med | 29.4 |
| mmlu_pro:business | 262 | 0.17 | 0.21 | 1.28 | 1.38 | 2.69 | 2.78 | 3.66 | haiku-med | 21.5 |
| mmlu_pro:chemistry | 377 | 0.22 | 0.26 | 1.78 | 1.79 | 3.38 | 3.7 | 5.21 | haiku-med | 23.7 |
| mmlu_pro:computer science | 135 | 0.14 | 0.17 | 1.19 | 1.33 | 2.24 | 2.2 | 2.97 | haiku-med | 21 |
| mmlu_pro:economics | 281 | 0.1 | 0.12 | 0.89 | 1.05 | 2.09 | 2.13 | 2.91 | haiku-med | 28.7 |
| mmlu_pro:engineering | 322 | 0.46 | 0.62 | 2.95 | 3.1 | 6.7 | 6.79 | 10.87 | haiku-med | 23.6 |
| mmlu_pro:health | 272 | 0.14 | 0.17 | 1.05 | 1.34 | 2.9 | 3.12 | 4.9 | haiku-med | 34.8 |
| mmlu_pro:history | 125 | 0.18 | 0.23 | 1.75 | 2.17 | 3.82 | 3.9 | 6.32 | haiku-med | 34.4 |
| mmlu_pro:law | 367 | 0.31 | 0.39 | 2.08 | 2.71 | 4.92 | 5.31 | 7.93 | haiku-med | 25.7 |
| mmlu_pro:math | 451 | 0.13 | 0.15 | 1.12 | 1.14 | 1.97 | 2.12 | 2.87 | haiku-med | 21.6 |
| mmlu_pro:other | 307 | 0.14 | 0.17 | 0.98 | 1.26 | 2.64 | 2.86 | 4.54 | haiku-med | 31.7 |
| mmlu_pro:philosophy | 165 | 0.19 | 0.21 | 1.21 | 1.52 | 2.91 | 2.93 | 5.02 | haiku-med | 27.1 |
| mmlu_pro:physics | 433 | 0.19 | 0.23 | 1.43 | 1.54 | 2.86 | 3 | 4.34 | haiku-med | 22.3 |
| mmlu_pro:psychology | 265 | 0.1 | 0.13 | 0.88 | 1.09 | 2.21 | 2.35 | 3.38 | haiku-med | 33.3 |

## <a id="2"></a>2. In which categories does Opus at its highest effort buy the most right answers per dollar over Haiku?

A row is a category, the best buy first. The dollars are what one more right answer costs when a task goes to `opus-xhigh` and not to `haiku-med`. An empty price means Opus is not more often right there.

The query is `warehouse/analyses/questions/q02_where_opus_buys_most.sql`.

```sql
with arms as (
    select
        category,
        tasks,
        arm,
        quality_share,
        list_cost_usd
    from marts.mart_arm_by_category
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
```

| place | category | tasks | haiku_med_right_percent | opus_xhigh_right_percent | added_points | added_usd_per_1000_tasks | usd_per_extra_right_answer |
|---|---|---|---|---|---|---|---|
| 1 | mmlu_pro:other | 307 | 78.2 | 92.8 | 14.7 | 4.1 | 0.028 |
| 2 | mmlu_pro:psychology | 265 | 83.8 | 94.3 | 10.6 | 3.1 | 0.0294 |
| 3 | mmlu_pro:business | 262 | 87.8 | 97.3 | 9.5 | 3.41 | 0.0358 |
| 4 | mmlu_pro:computer science | 135 | 88.1 | 95.6 | 7.4 | 2.71 | 0.0366 |
| 5 | mmlu_pro:economics | 281 | 87.9 | 95 | 7.1 | 2.67 | 0.0375 |
| 6 | mmlu_pro:health | 272 | 78.7 | 89.7 | 11 | 4.29 | 0.0389 |
| 7 | mmlu_pro:philosophy | 165 | 80 | 90.9 | 10.9 | 4.41 | 0.0404 |
| 8 | mmlu_pro:law | 367 | 75.5 | 89.6 | 14.2 | 6.88 | 0.0485 |
| 9 | mmlu_pro:biology | 238 | 94.1 | 98.7 | 4.6 | 2.83 | 0.0613 |
| 10 | mmlu_pro:physics | 433 | 90.1 | 96.3 | 6.2 | 4 | 0.0642 |
| 11 | mmlu_pro:history | 125 | 77.6 | 84.8 | 7.2 | 5.21 | 0.0724 |
| 12 | mmlu_pro:engineering | 322 | 82 | 91.9 | 9.9 | 9.62 | 0.0968 |
| 13 | mmlu_pro:math | 451 | 94.9 | 96.7 | 1.8 | 2.65 | 0.1492 |
| 14 | mmlu_pro:chemistry | 377 | 90.7 | 93.4 | 2.7 | 4.67 | 0.176 |
| 15 | livecodebench:hard | 315 | 79 | 91.4 | 12.4 | 28.85 | 0.233 |
| 16 | livecodebench:medium | 358 | 92.2 | 96.4 | 4.2 | 13.37 | 0.319 |
| 17 | livecodebench:easy | 294 | 99 | 99.3 | 0.3 | 6.63 | 1.9499 |

## <a id="3"></a>3. How often is a cheaper arm right where the dearest arm is wrong, and the other way round?

A row is one cheaper arm against `opus-xhigh`, in one family or in both. If the two middle counts are close, the dear arm corrects about as many answers as it spoils, and its extra cost buys little.

The query is `warehouse/analyses/questions/q03_cheap_right_dear_wrong.sql`.

```sql
with against_the_dearest as (
    select
        scope,
        first_arm as cheaper_arm,
        tasks,
        both_right,
        only_first_right as only_the_cheaper_right,
        only_second_right as only_opus_xhigh_right,
        neither_right
    from marts.mart_arm_pairs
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
    round(100 * (cast(only_the_cheaper_right as double) / nullif(cast(only_the_cheaper_right + neither_right as double), 0)), 1)
        as cheaper_right_percent_where_opus_xhigh_wrong,
    rank() over (partition by scope order by only_opus_xhigh_right - only_the_cheaper_right) as place_in_scope
from against_the_dearest
order by scope, place_in_scope, cheaper_arm
```

| scope | cheaper_arm | tasks | both_right | only_the_cheaper_right | only_opus_xhigh_right | neither_right | net_tasks_won_by_opus_xhigh | cheaper_right_percent_where_opus_xhigh_wrong | place_in_scope |
|---|---|---|---|---|---|---|---|---|---|
| all | opus-med | 4,967 | 4,621 | 26 | 55 | 265 | 29 | 8.9 | 1 |
| all | opus-low | 4,967 | 4,614 | 22 | 62 | 269 | 40 | 7.6 | 2 |
| all | sonnet-med | 4,967 | 4,445 | 30 | 231 | 261 | 201 | 10.3 | 3 |
| all | sonnet-low | 4,967 | 4,416 | 42 | 260 | 249 | 218 | 14.4 | 4 |
| all | haiku-high | 4,967 | 4,261 | 47 | 415 | 244 | 368 | 16.2 | 5 |
| all | haiku-med | 4,967 | 4,243 | 53 | 433 | 238 | 380 | 18.2 | 6 |
| livecodebench | opus-low | 967 | 918 | 1 | 7 | 41 | 6 | 2.4 | 1 |
| livecodebench | opus-med | 967 | 918 | 1 | 7 | 41 | 6 | 2.4 | 1 |
| livecodebench | sonnet-low | 967 | 904 | 3 | 21 | 39 | 18 | 7.1 | 3 |
| livecodebench | sonnet-med | 967 | 904 | 2 | 21 | 40 | 19 | 4.8 | 4 |
| livecodebench | haiku-high | 967 | 877 | 6 | 48 | 36 | 42 | 14.3 | 5 |
| livecodebench | haiku-med | 967 | 862 | 8 | 63 | 34 | 55 | 19 | 6 |
| mmlu_pro | opus-med | 4,000 | 3,703 | 25 | 48 | 224 | 23 | 10 | 1 |
| mmlu_pro | opus-low | 4,000 | 3,696 | 21 | 55 | 228 | 34 | 8.4 | 2 |
| mmlu_pro | sonnet-med | 4,000 | 3,541 | 28 | 210 | 221 | 182 | 11.2 | 3 |
| mmlu_pro | sonnet-low | 4,000 | 3,512 | 39 | 239 | 210 | 200 | 15.7 | 4 |
| mmlu_pro | haiku-med | 4,000 | 3,381 | 45 | 370 | 204 | 325 | 18.1 | 5 |
| mmlu_pro | haiku-high | 4,000 | 3,384 | 41 | 367 | 208 | 326 | 16.5 | 6 |

## <a id="4"></a>4. Which tasks does every arm get wrong, and how many of them carry a flag?

A row is a family and how many of the seven arms were right on a task. The row with 0 holds the tasks that no arm solved. A flag marks a task whose key or tests are in doubt, so a high share of flags there says that part of what looks like a hard task is a wrong task.

The query is `warehouse/analyses/questions/q04_tasks_every_arm_gets_wrong.sql`.

```sql
with seven_arms as (
    select count(*) as arms
    from marts.dim_arms
    where is_in_wide
),

per_task as (
    select
        answers.task_id,
        answers.family,
        count(*) as arms_asked,
        sum(answers.quality) as arms_right
    from marts.fct_answers as answers
    where answers.is_main
    group by answers.task_id, answers.family
),

complete as (
    -- Only the tasks that all seven arms answered, as in the reports.
    select per_task.*
    from per_task
    cross join seven_arms
    where per_task.arms_asked = seven_arms.arms
),

flagged as (
    select
        complete.family,
        complete.arms_right,
        count(*) as tasks,
        cast(sum(case when tasks.is_flagged then 1 else 0 end) as bigint) as flagged_tasks
    from complete
    inner join marts.dim_tasks as tasks
        on complete.task_id = tasks.task_id
    group by complete.family, complete.arms_right
)

select
    family,
    arms_right,
    tasks,
    round(100 * (cast(tasks as double) / nullif(cast(sum(tasks) over (partition by family) as double), 0)), 2) as percent_of_the_family,
    flagged_tasks,
    round(100 * (cast(flagged_tasks as double) / nullif(cast(tasks as double), 0)), 1) as flagged_percent,
    sum(tasks) over (partition by family order by arms_right) as tasks_with_at_most_this_many_right
from flagged
order by family, arms_right
```

| family | arms_right | tasks | percent_of_the_family | flagged_tasks | flagged_percent | tasks_with_at_most_this_many_right |
|---|---|---|---|---|---|---|
| livecodebench | 0 | 34 | 3.52 | 13 | 38.2 | 34 |
| livecodebench | 1 | 2 | 0.21 | 0 | 0 | 36 |
| livecodebench | 2 | 7 | 0.72 | 0 | 0 | 43 |
| livecodebench | 3 | 5 | 0.52 | 0 | 0 | 48 |
| livecodebench | 4 | 9 | 0.93 | 1 | 11.1 | 57 |
| livecodebench | 5 | 30 | 3.1 | 0 | 0 | 87 |
| livecodebench | 6 | 48 | 4.96 | 0 | 0 | 135 |
| livecodebench | 7 | 832 | 86.04 | 6 | 0.7 | 967 |
| mmlu_pro | 0 | 162 | 4.05 | 0 | 0 | 162 |
| mmlu_pro | 1 | 40 | 1 | 0 | 0 | 202 |
| mmlu_pro | 2 | 52 | 1.3 | 0 | 0 | 254 |
| mmlu_pro | 3 | 108 | 2.7 | 0 | 0 | 362 |
| mmlu_pro | 4 | 76 | 1.9 | 0 | 0 | 438 |
| mmlu_pro | 5 | 181 | 4.52 | 0 | 0 | 619 |
| mmlu_pro | 6 | 177 | 4.42 | 0 | 0 | 796 |
| mmlu_pro | 7 | 3,204 | 80.1 | 0 | 0 | 4,000 |

## <a id="5"></a>5. On which day, and under which prompt, did the models refuse to answer?

A row is a day, a family and a prompt. Look at December 23 under the bank's prompt for MMLU-Pro, and at the days after it, when the answer-only prompt was in use.

The query is `warehouse/analyses/questions/q05_refusals_by_day_and_prompt.sql`.

```sql
with per_day as (
    select
        sent_on,
        family,
        prompt,
        sum(answers) as answers,
        sum(refusals) as refusals,
        sum(refusals_after_thinking) as refusals_after_thinking
    from marts.mart_refusals
    group by sent_on, family, prompt
)

select
    sent_on,
    family,
    prompt,
    answers,
    refusals,
    round(100 * (cast(refusals as double) / nullif(cast(answers as double), 0)), 2) as refused_percent,
    refusals_after_thinking,
    sum(refusals) over (partition by family order by sent_on, prompt) as refusals_so_far_in_the_family,
    round(
        100 * (cast(refusals as double) / nullif(cast(sum(refusals) over (partition by family) as double), 0)),
        1
    ) as percent_of_the_family_refusals
from per_day
order by family, sent_on, prompt
```

| sent_on | family | prompt | answers | refusals | refused_percent | refusals_after_thinking | refusals_so_far_in_the_family | percent_of_the_family_refusals |
|---|---|---|---|---|---|---|---|---|
| 2026-12-22 | livecodebench | bank | 526 | 0 | 0 | 0 | 0 | 0 |
| 2026-12-23 | livecodebench | bank | 3,445 | 16 | 0.46 | 0 | 16 | 94.1 |
| 2026-12-24 | livecodebench | bank | 3,626 | 1 | 0.03 | 0 | 17 | 5.9 |
| 2026-12-25 | livecodebench | bank | 1,727 | 0 | 0 | 0 | 17 | 0 |
| 2026-12-22 | mmlu_pro | bank | 1,422 | 2 | 0.14 | 0 | 2 | 0.3 |
| 2026-12-23 | mmlu_pro | answer_only | 16,173 | 8 | 0.05 | 1 | 10 | 1 |
| 2026-12-23 | mmlu_pro | bank | 2,508 | 759 | 30.26 | 26 | 769 | 98.2 |
| 2026-12-24 | mmlu_pro | answer_only | 12,235 | 2 | 0.02 | 0 | 771 | 0.3 |
| 2026-12-25 | mmlu_pro | answer_only | 5,000 | 2 | 0.04 | 0 | 773 | 0.3 |

## <a id="6"></a>6. How close was the projection made before each run to the bill?

A row is a run, in the order the runs were sent. A ratio under 1 means the run cost less than was projected. A run with no projection was not planned ahead: a probe, a retry, or the judge.

The query is `warehouse/analyses/questions/q06_projection_against_the_bill.sql`.

```sql
select
    gate,
    run,
    requests,
    round(projected_before_usd, 4) as projected_before_usd,
    round(projected_when_sent_usd, 4) as projected_when_sent_usd,
    round(billed_usd, 4) as billed_usd,
    round((cast(billed_usd as double) / nullif(cast(projected_before_usd as double), 0)), 3) as billed_over_projected,
    round(billed_usd - projected_before_usd, 4) as billed_minus_projected_usd,
    case
        when projected_before_usd is not null
            then rank() over (
                order by abs(coalesce((cast(billed_usd as double) / nullif(cast(projected_before_usd as double), 0)), 1) - 1) desc
            )
    end as place_by_miss
from marts.mart_spend_by_run
order by run_order
```

| gate | run | requests | projected_before_usd | projected_when_sent_usd | billed_usd | billed_over_projected | billed_minus_projected_usd | place_by_miss |
|---|---|---|---|---|---|---|---|---|
| 2A | smoke | 18 | 0.6617 | 0.5928 | 0.1333 | 0.201 | -0.5284 | 3 |
| 2A | p1 | 1,080 | 4.4196 | 4.4031 | 3.8314 | 0.867 | -0.5882 | 16 |
| 2A | p2 | 640 | 2.8219 | 2.8219 | 2.1729 | 0.77 | -0.649 | 14 |
| 2A | p3 | 60 | 0.6576 | 0.6576 | 0.4293 | 0.653 | -0.2283 | 8 |
| 2A | p4 | 150 | 1.3862 | 1.3746 | 0.8889 | 0.641 | -0.4973 | 7 |
| 2B | bsmoke | 3 | 0.0039 | 0.0038 | 0.0015 | 0.395 | -0.0023 | 5 |
| 2B | b0 | 344 | 0.1132 | 0.1259 | 0.1373 | 1.213 | 0.0241 | 15 |
| 2B | b1 | 3,702 | 58.7341 | 14.5226 | 7.9727 | 0.136 | -50.7613 | 2 |
| 2B | cprobe | 70 | 0.8089 | 0.1377 | 0.0534 | 0.066 | -0.7555 | 1 |
| 2B | c0 | 1,380 | 0.7564 | 1.0103 | 0.9506 | 1.257 | 0.1942 | 12 |
| 2B | c1 | 23,979 | 35.9145 | 38.1836 | 27.505 | 0.766 | -8.4095 | 13 |
| 2B | c2 | 3,500 | 7.2639 | 7.2535 | 5.0647 | 0.697 | -2.1993 | 9 |
| 2B | c4 | 62 | 0.6225 | 0.6225 | 0.5514 | 0.886 | -0.0711 | 18 |
| 2C | dsmoke | 6 | 0.1494 | 0.118 | 0.039 | 0.261 | -0.1104 | 4 |
| 2C | d0 | 688 | 2.4708 | 2.7287 | 2.158 | 0.873 | -0.3128 | 17 |
| 2C | d1 | 9,934 | 36.1785 | 35.076 | 25.9414 | 0.717 | -10.2372 | 10 |
| 2C | d2 | 1,400 | 5.9972 | 5.9928 | 4.3475 | 0.725 | -1.6497 | 11 |
| 2A | judge | 600 | 0.0167 | 0.0162 | 0.0243 | 1.453 | 0.0076 | 6 |

## <a id="7"></a>7. How did each gate's spend run up against its cap, day by day?

A row is a gate and a day. The running total never passes the cap. The last row of a gate is what the gate cost.

The query is `warehouse/analyses/questions/q07_running_spend_against_the_cap.sql`.

```sql
with per_day as (
    select
        gate,
        sent_on,
        sum(requests) as requests,
        sum(billed_usd) as billed_usd
    from marts.fct_spend
    group by gate, sent_on
),

caps as (
    select
        gate,
        max(cap_usd) as cap_usd
    from marts.mart_spend_by_run
    group by gate
),

running as (
    select
        per_day.gate,
        per_day.sent_on,
        per_day.requests,
        per_day.billed_usd,
        sum(per_day.billed_usd) over (partition by per_day.gate order by per_day.sent_on) as billed_so_far_usd,
        sum(per_day.requests) over (partition by per_day.gate order by per_day.sent_on) as requests_so_far
    from per_day
)

select
    running.gate,
    running.sent_on,
    running.requests,
    round(running.billed_usd, 4) as billed_usd,
    running.requests_so_far,
    round(running.billed_so_far_usd, 4) as billed_so_far_usd,
    caps.cap_usd,
    round(100 * (cast(running.billed_so_far_usd as double) / nullif(cast(caps.cap_usd as double), 0)), 1) as percent_of_the_cap_used,
    round(caps.cap_usd - running.billed_so_far_usd, 4) as cap_left_usd
from running
inner join caps
    on running.gate = caps.gate
order by running.gate, running.sent_on
```

| gate | sent_on | requests | billed_usd | requests_so_far | billed_so_far_usd | cap_usd | percent_of_the_cap_used | cap_left_usd |
|---|---|---|---|---|---|---|---|---|
| 2A | 2026-12-22 | 2,548 | 7.4801 | 2,548 | 7.4801 | 30 | 24.9 | 22.5199 |
| 2B | 2026-12-23 | 22,480 | 24.9546 | 22,480 | 24.9546 | 70 | 35.6 | 45.0454 |
| 2B | 2026-12-24 | 10,560 | 17.2822 | 33,040 | 42.2367 | 70 | 60.3 | 27.7633 |
| 2C | 2026-12-24 | 5,301 | 12.2333 | 5,301 | 12.2333 | 50 | 24.5 | 37.7667 |
| 2C | 2026-12-25 | 6,727 | 20.2526 | 12,028 | 32.4858 | 50 | 65 | 17.5142 |

## <a id="8"></a>8. What would a million requests a month cost, and how many would be right, under four ways to serve them?

A row is one way to serve the pooled workload, at list price. The first two send everything to one arm. The best mix splits the traffic between two arms without looking at the task. The category plan sends each category where the plan says. Both are drawn on all tasks. The plan is also fitted on them, so its row is in sample: it describes these answers and is no forecast. The held-out numbers are in the reports.

The query is `warehouse/analyses/questions/q08_a_million_requests_a_month.sql`.

```sql
with single_arms as (
    select
        case arm
            when 'opus-xhigh' then 1
            else 2
        end as place,
        'every request to ' || arm as way,
        list_cost_usd,
        quality_share
    from marts.mart_arm_summary
    where
        menu = 'wide'
        and workload = 'pooled'
        and arm in ('opus-xhigh', 'opus-med')
),

best_mix as (
    select
        3 as place,
        'the best mix of two arms at 25% of the cost of opus-xhigh' as way,
        budget_usd as list_cost_usd,
        best_mix_quality_share as quality_share
    from marts.mart_best_mix_budgets
    where
        menu = 'wide'
        and workload = 'pooled'
        and budget_share = 0.25
),

category_plan as (
    select
        4 as place,
        'the category plan at 25% of the cost of opus-xhigh, in sample' as way,
        sum(workload_share * list_cost_in_sample_usd) as list_cost_usd,
        sum(workload_share * quality_in_sample_share) as quality_share
    from marts.mart_plan_in_use
    where
        menu = 'wide'
        and budget_share = 0.25
),

ways as (
    select * from single_arms
    union all
    select * from best_mix
    union all
    select * from category_plan
)

select
    way,
    round(1000000 * list_cost_usd, 0) as usd_a_month,
    round(1000000 * quality_share, 0) as right_answers_a_month,
    round(1000000 * (first_value(list_cost_usd) over (order by place) - list_cost_usd), 0)
        as usd_less_than_opus_xhigh,
    round(1000000 * (first_value(quality_share) over (order by place) - quality_share), 0)
        as right_answers_fewer_than_opus_xhigh,
    round(100 * (cast(list_cost_usd as double) / nullif(cast(first_value(list_cost_usd) over (order by place) as double), 0)), 1)
        as percent_of_the_cost_of_opus_xhigh
from ways
order by place
```

| way | usd_a_month | right_answers_a_month | usd_less_than_opus_xhigh | right_answers_fewer_than_opus_xhigh | percent_of_the_cost_of_opus_xhigh |
|---|---|---|---|---|---|
| every request to opus-xhigh | 5,533 | 939,164 | 0 | 0 | 100 |
| every request to opus-med | 3,934 | 933,380 | 1,599 | 5,784 | 71.1 |
| the best mix of two arms at 25% of the cost of opus-xhigh | 1,383 | 885,399 | 4,150 | 53,765 | 25 |
| the category plan at 25% of the cost of opus-xhigh, in sample | 1,383 | 911,182 | 4,150 | 27,982 | 25 |

## <a id="9"></a>9. Does the cheap arm's own thinking length say when the dear arm is worth its price?

The tasks of a family are cut into ten groups of equal size by how many tokens `haiku-med` thought, the shortest thinking first. A row is one group. Where the cheap arm thinks long, compare its share right with the dear arm's: a wide gap there is where the money buys something.

The query is `warehouse/analyses/questions/q09_by_the_cheap_arms_thinking.sql`.

```sql
with cheap as (
    select
        task_id,
        family,
        thinking_tokens,
        quality,
        list_cost_usd
    from marts.fct_answers
    where
        is_main
        and arm = 'haiku-med'
),

dear as (
    select
        task_id,
        quality,
        list_cost_usd
    from marts.fct_answers
    where
        is_main
        and arm = 'opus-xhigh'
),

grouped as (
    select
        cheap.family,
        cheap.thinking_tokens,
        cheap.quality as cheap_quality,
        cheap.list_cost_usd as cheap_cost_usd,
        dear.quality as dear_quality,
        dear.list_cost_usd as dear_cost_usd,
        -- Ties in the number of tokens are broken by the task's name, so the groups are the same on every run.
        ntile(10) over (partition by cheap.family order by cheap.thinking_tokens, cheap.task_id) as tenth
    from cheap
    inner join dear
        on cheap.task_id = dear.task_id
)

select
    family,
    tenth,
    count(*) as tasks,
    min(thinking_tokens) as fewest_thinking_tokens,
    max(thinking_tokens) as most_thinking_tokens,
    round(100 * avg(cast(cheap_quality as double)), 1) as haiku_med_right_percent,
    round(100 * avg(cast(dear_quality as double)), 1) as opus_xhigh_right_percent,
    round(100 * (avg(cast(dear_quality as double)) - avg(cast(cheap_quality as double))), 1) as gap_points,
    round(1000 * avg(cheap_cost_usd), 2) as haiku_med_usd_per_1000_tasks,
    round(1000 * avg(dear_cost_usd), 2) as opus_xhigh_usd_per_1000_tasks
from grouped
group by family, tenth
order by family, tenth
```

| family | tenth | tasks | fewest_thinking_tokens | most_thinking_tokens | haiku_med_right_percent | opus_xhigh_right_percent | gap_points | haiku_med_usd_per_1000_tasks | opus_xhigh_usd_per_1000_tasks |
|---|---|---|---|---|---|---|---|---|---|
| livecodebench | 1 | 97 | 0 | 0 | 99 | 97.9 | -1 | 0.27 | 10.87 |
| livecodebench | 2 | 97 | 0 | 0 | 96.9 | 99 | 2.1 | 0.24 | 9.83 |
| livecodebench | 3 | 97 | 0 | 0 | 96.9 | 99 | 2.1 | 0.25 | 9.46 |
| livecodebench | 4 | 97 | 0 | 0 | 94.8 | 96.9 | 2.1 | 0.25 | 9.19 |
| livecodebench | 5 | 97 | 0 | 0 | 93.8 | 96.9 | 3.1 | 0.24 | 7.92 |
| livecodebench | 6 | 97 | 0 | 505 | 94.8 | 96.9 | 2.1 | 0.4 | 11.15 |
| livecodebench | 7 | 97 | 507 | 854 | 93.8 | 93.8 | 0 | 0.73 | 16.24 |
| livecodebench | 8 | 96 | 859 | 1,375 | 84.4 | 92.7 | 8.3 | 1.04 | 22 |
| livecodebench | 9 | 96 | 1,384 | 3,111 | 85.4 | 95.8 | 10.4 | 1.61 | 28.26 |
| livecodebench | 10 | 96 | 3,141 | 20,000 | 59.4 | 87.5 | 28.1 | 5.63 | 49.84 |
| mmlu_pro | 1 | 400 | 0 | 0 | 95 | 96.8 | 1.8 | 0.04 | 2.1 |
| mmlu_pro | 2 | 400 | 0 | 0 | 93 | 96.5 | 3.5 | 0.04 | 2.11 |
| mmlu_pro | 3 | 400 | 0 | 50 | 95 | 97 | 2 | 0.04 | 1.75 |
| mmlu_pro | 4 | 400 | 50 | 96 | 94.5 | 97.8 | 3.3 | 0.07 | 2.27 |
| mmlu_pro | 5 | 400 | 96 | 143 | 94.8 | 96.3 | 1.5 | 0.09 | 3.09 |
| mmlu_pro | 6 | 400 | 143 | 204 | 88 | 94 | 6 | 0.12 | 4.01 |
| mmlu_pro | 7 | 400 | 204 | 281 | 81.8 | 90.8 | 9 | 0.16 | 4.94 |
| mmlu_pro | 8 | 400 | 281 | 394 | 77.3 | 91.5 | 14.3 | 0.21 | 5.56 |
| mmlu_pro | 9 | 400 | 394 | 589 | 72.8 | 89.5 | 16.8 | 0.28 | 7.06 |
| mmlu_pro | 10 | 400 | 589 | 7,090 | 64.5 | 87.8 | 23.2 | 0.56 | 12.77 |

## <a id="10"></a>10. Inside one model, what does a step up in effort cost for each right answer it adds?

A row is a step from one effort level to the next, in one workload, the best buy of the workload first. An empty price means the step added no right answers on these tasks.

The query is `warehouse/analyses/questions/q10_the_price_of_more_effort.sql`.

```sql
select
    workload,
    from_arm,
    to_arm,
    tasks,
    round(100 * quality_difference, 2) as added_points,
    tasks_better,
    tasks_worse,
    round(cost_ratio, 2) as times_the_cost,
    round(1000 * added_cost_usd, 2) as added_usd_per_1000_tasks,
    round(usd_per_extra_right_answer, 4) as usd_per_extra_right_answer,
    case
        when usd_per_extra_right_answer is not null
            then rank() over (partition by workload order by coalesce(usd_per_extra_right_answer, 1e9))
    end as place_in_workload
from marts.mart_effort_steps
where kind = 'step'
order by workload, coalesce(usd_per_extra_right_answer, 1e9), step_order
```

| workload | from_arm | to_arm | tasks | added_points | tasks_better | tasks_worse | times_the_cost | added_usd_per_1000_tasks | usd_per_extra_right_answer | place_in_workload |
|---|---|---|---|---|---|---|---|---|---|---|
| livecodebench | haiku-med | haiku-high | 967 | 1.34 | 33 | 20 | 1.25 | 0.26 | 0.0194 | 1 |
| livecodebench | opus-med | opus-xhigh | 967 | 0.62 | 7 | 1 | 1.2 | 2.86 | 0.4603 | 2 |
| livecodebench | sonnet-low | sonnet-med | 967 | -0.1 | 6 | 7 | 1.06 | 0.41 |  |  |
| livecodebench | opus-low | opus-med | 967 | 0 | 4 | 4 | 1.02 | 0.22 |  |  |
| mmlu_pro | sonnet-low | sonnet-med | 4,000 | 0.45 | 76 | 58 | 1.14 | 0.17 | 0.0384 | 1 |
| mmlu_pro | opus-low | opus-med | 4,000 | 0.27 | 38 | 27 | 1.05 | 0.16 | 0.058 | 2 |
| mmlu_pro | opus-med | opus-xhigh | 4,000 | 0.57 | 48 | 25 | 1.49 | 1.5 | 0.2604 | 3 |
| mmlu_pro | haiku-med | haiku-high | 4,000 | -0.03 | 87 | 88 | 1.23 | 0.04 |  |  |
| pooled | sonnet-low | sonnet-med | 4,967 | 0.41 | 82 | 65 | 1.11 | 0.19 | 0.0466 | 1 |
| pooled | opus-low | opus-med | 4,967 | 0.25 | 42 | 31 | 1.04 | 0.16 | 0.0646 | 2 |
| pooled | haiku-med | haiku-high | 4,967 | 0.08 | 120 | 108 | 1.24 | 0.05 | 0.0703 | 3 |
| pooled | opus-med | opus-xhigh | 4,967 | 0.58 | 55 | 26 | 1.41 | 1.6 | 0.2765 | 4 |
