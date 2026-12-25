# The warehouse in numbers

Written by `python -m tollgate.warehouse.pages` from the results files in `results/warehouse/`. Do not edit
it by hand. `make warehouse-report` writes those files and this page. Every number in
`docs/gates/GATE-3A-REPORT.md` is on this page.

## What one build makes

From `results/warehouse/build.json`.

| What | Count |
|---|---|
| dbt | 1.12.8 |
| Adapter | duckdb |
| DuckDB | 2.0.1 |
| Sources, one raw table per committed file | 17 |
| Seeds | 10 |
| Models | 44 |
| Models in staging | 17 |
| Models in intermediate | 8 |
| Models in marts | 19 |
| Models built incrementally | 1 |
| Models built as a table | 18 |
| Models built as a view | 25 |
| Marts with an enforced contract | 19 of 19 |
| Columns of marts with a description | 253 of 253 |
| Data tests | 258 |
| Data tests of kind `accepted_values` | 21 |
| Data tests of kind `not_null` | 142 |
| Data tests of kind `relationships` | 16 |
| Data tests of kind `unique` | 35 |
| Data tests of kind `unique_combination` | 32 |
| Singular tests, the rules of the harness | 12 |
| Unit tests | 4 |
| Analyses in `first_queries` | 5 |
| Analyses in `parity` | 36 |
| Analyses in `questions` | 10 |
| Macros of this project | 27 |
| Nodes that one `dbt build` runs | 316 |
| Result of the build, model: success | 44 |
| Result of the build, seed: success | 10 |
| Result of the build, test: pass | 258 |
| Result of the build, unit_test: pass | 4 |

The singular tests: `batch_is_billed_at_half_the_list_price`, `cost_is_tokens_times_price`, `every_landed_answer_is_in_the_fact`, `every_mart_column_has_a_description`, `main_task_has_one_answer_per_arm`, `no_gate_is_over_its_cap`, `outcome_follows_stop_reason`, `pilot_bank_agrees_with_bank_scores`, `plan_shares_add_up_to_one`, `refusal_and_cut_off_score_zero`, `spend_adds_up_to_the_answers`, `thinking_is_inside_the_output`.

The unit tests: `best_mix_keeps_only_the_corners`, `best_mix_quality_at_a_budget`, `pooled_weight_follows_the_bank`, `wilson_interval_of_a_share`.

## Rows

The raw tables, as landed.

| Raw table | File | Rows |
|---|---|---|
| `raw.bank_scores` | `results/live/bank_scores.csv` | 25,915 |
| `raw.category_plan` | `results/warehouse/category_plan.csv` | 178 |
| `raw.effort_plans` | `results/live/effort_plans.csv` | 16 |
| `raw.effort_spend` | `results/live/effort_spend.csv` | 117 |
| `raw.eval_plans` | `results/live/eval_plans.csv` | 53 |
| `raw.eval_scores` | `results/live/eval_scores.csv` | 44,652 |
| `raw.eval_spend` | `results/live/eval_spend.csv` | 310 |
| `raw.eval_token_limit` | `results/live/eval_token_limit.csv` | 62 |
| `raw.judge_verdicts` | `results/live/judge_verdicts.csv` | 600 |
| `raw.live_flags` | `configs/live_flags.csv` | 26 |
| `raw.live_manifest` | `configs/live_manifest.csv` | 5,183 |
| `raw.live_prompts` | `configs/live_prompts.csv` | 4,128 |
| `raw.pilot_bank` | `results/live/pilot_bank.csv` | 1,080 |
| `raw.pilot_plans` | `results/live/pilot_plans.csv` | 40 |
| `raw.pilot_scores` | `results/live/pilot_scores.csv` | 1,948 |
| `raw.pilot_spend` | `results/live/pilot_spend.csv` | 190 |
| `raw.public_tests` | `results/live/public_tests.csv` | 2,510 |

All raw tables together hold 87,008 rows.

The marts.

| Mart | Rows |
|---|---|
| `dim_arms` | 9 |
| `dim_menu_arms` | 12 |
| `dim_runs` | 18 |
| `dim_tasks` | 5,183 |
| `fct_answers` | 46,662 |
| `fct_bank_answers` | 25,915 |
| `fct_judge_verdicts` | 600 |
| `fct_public_test_runs` | 2,510 |
| `fct_spend` | 70 |
| `mart_arm_by_category` | 119 |
| `mart_arm_pairs` | 63 |
| `mart_arm_summary` | 36 |
| `mart_best_mix_budgets` | 30 |
| `mart_best_mix_points` | 28 |
| `mart_effort_steps` | 18 |
| `mart_plan_in_use` | 170 |
| `mart_refusals` | 122 |
| `mart_spend_by_run` | 18 |
| `mart_two_answers` | 19 |

## Parity checks

From `results/warehouse/parity.json`. Each check runs its queries on the marts and compares every row with
the results file. A count, a text and a true or false must be the same. A number may differ by a relative
1e-09. An exact 0 on one side and a number under 1e-15 on the
other count as the same. That last rule was added after the first run of P03 and P04 was known: a report
holds 5.4e-20 where the warehouse has an exact 0, as the lower end of the interval of a share of 0.

| Check | What is rebuilt | It must equal | Queries in `warehouse/analyses/parity/` | Rows | Values | Largest relative difference | Result |
|---|---|---|---|---|---|---|---|
| P01 | Rows of the answers fact per file and run | the row counts of the three score files | `p01_answers_per_file_and_run` | 17 | 17 | 0 | equal |
| P02 | Tasks, arms and runs | the task list and the config | `p02_tasks_arms_and_runs` | 10 | 10 | 0 | equal |
| P03 | Arm summary, five arms | live/evaluation single_arms | `p03_five_arms` | 15 | 240 | 5.3e-14 | equal |
| P04 | Arm summary, seven arms | live/effort arms | `p04_seven_arms` | 21 | 483 | 5.4e-14 | equal |
| P05 | Arm by category | live/effort and live/evaluation by_category | `p05_arm_by_category` | 204 | 1,224 | 1.7e-15 | equal |
| P06 | Effort steps | live/effort steps and against_reference, without the bootstrap interval | `p06_effort_steps` | 18 | 126 | 4.8e-14 | equal |
| P07 | The best mix | the routing code's upper envelope and its quality at five budgets, on all tasks | `p07a_best_mix_points`, `p07b_best_mix_budgets` | 58 | 144 | 1.3e-15 | equal |
| P08 | Arm pairs | a count in Python on the same table | `p08_arm_pairs` | 63 | 315 | 0 | equal |
| P09 | Two answers | noise of live/pilot, live/evaluation and live/effort | `p09_two_answers` | 19 | 177 | 0 | equal |
| P10 | Refusals | live/evaluation refusals, retired_arms, refused_without_thinking, live/refusal_check block_1_by_category, live/effort refusals | `p10a_refused_by_prompt`, `p10b_refused_in_block_1`, `p10c_retired_arms`, `p10d_refused_coding_by_thinking`, `p10e_new_arms_by_run` | 140 | 578 | 1.2e-15 | equal |
| P11 | Spend | spend of live/pilot, live/evaluation and live/effort, and the three ledger totals | `p11a_spend_by_run`, `p11b_spend_by_gate`, `p11c_ledger_totals` | 24 | 93 | 6.2e-16 | equal |
| P12 | The plan in use | analysis.plan on all tasks: quality, cost and shares, in sample | `p12a_plan_totals`, `p12b_plan_shares` | 180 | 870 | 8.3e-16 | equal |
| P13 | The pilot's arms | live/pilot results and same_tasks_as_extra_arm: counts, shares and means | `p13a_pilot_arms`, `p13b_pilot_same_tasks` | 42 | 1,836 | 8.3e-16 | equal |
| P14 | Calibration tasks | calibration of live/evaluation and live/effort: counts, shares and means | `p14_calibration` | 14 | 602 | 6.4e-16 | equal |
| P15 | Both prompts | live/evaluation prompts | `p15a_both_prompts`, `p15b_both_prompts_paired` | 15 | 165 | 7.9e-16 | equal |
| P16 | More effort, Gate 2B | live/evaluation effort | `p16_more_effort_gate_2b` | 4 | 108 | 1.3e-15 | equal |
| P17 | The token limit | live/evaluation token_limit | `p17_token_limit` | 10 | 80 | 1.6e-16 | equal |
| P18 | The bank's models | live/pilot bank, and the bank's rows of live/evaluation single_arms | `p18a_bank_models_pilot`, `p18b_bank_models_evaluation` | 40 | 355 | 5.9e-14 | equal |
| P19 | Our graders against the bank's | live/grader_parity: answers graded, cut-off answers, and the same score with the cut-off rule | `p19a_graders_on_the_bank`, `p19b_multiple_choice_graded` | 7 | 18 | 0 | equal |
| P20 | The judge | live/judge_check confusion | `p20_judge` | 4 | 4 | 0 | equal |
| P21 | The public tests | the same count in Python on the file | `p21_public_tests` | 8 | 40 | 0 | equal |
| P22 | Shared mistakes | live/pilot shared_misses | `p22_shared_mistakes` | 12 | 12 | 0 | equal |
| P23 | The probe asked twice | live/escalation asked_twice | `p23a_probe_asked_twice`, `p23b_probe_asked_twice_by_arm` | 24 | 36 | 0 | equal |

23 of 23 checks are equal, on 7,533 values of 949 rows. The largest relative difference is 5.9e-14.

## A build in two steps against a build from nothing

From `results/warehouse/incremental.json`. Gates 2A and 2B are landed and built, then Gate 2C is landed and
built on top. The first landing brings 72,159 rows and the second 14,849. Landing either a second time brings 0 and 0. The fact holds 34,634 answers after the first build and 46,662 after the second. The load time of a row is not compared, because two loads have two times.

Facts and dimensions must be the same in every value. The tables of the reports hold means, and they are
compared at the tolerance of the parity checks. That split was made after the first comparison was known:
it found means that differ in their last digits. The control below shows that two builds from nothing
differ the same way. The counts of such values move a little from run to run.

| Mart | Rows | Values | It must be | Values not the same in every bit | Largest relative difference | Result |
|---|---|---|---|---|---|---|
| `dim_arms` | 9 | 99 | the same in every value | 0 | 0 | same |
| `dim_menu_arms` | 12 | 60 | the same in every value | 0 | 0 | same |
| `dim_runs` | 18 | 180 | the same in every value | 0 | 0 | same |
| `dim_tasks` | 5,183 | 62,196 | the same in every value | 0 | 0 | same |
| `fct_answers` | 46,662 | 1,773,156 | the same in every value | 0 | 0 | same |
| `fct_bank_answers` | 25,915 | 362,810 | the same in every value | 0 | 0 | same |
| `fct_judge_verdicts` | 600 | 8,400 | the same in every value | 0 | 0 | same |
| `fct_public_test_runs` | 2,510 | 27,610 | the same in every value | 0 | 0 | same |
| `fct_spend` | 70 | 700 | the same in every value | 0 | 0 | same |
| `mart_arm_by_category` | 119 | 1,190 | within 1e-09 | 10 | 3.3e-16 | same |
| `mart_arm_pairs` | 63 | 567 | within 1e-09 | 0 | 0 | same |
| `mart_arm_summary` | 36 | 828 | within 1e-09 | 207 | 1.2e-13 | same |
| `mart_best_mix_budgets` | 30 | 270 | within 1e-09 | 31 | 1.1e-15 | same |
| `mart_best_mix_points` | 28 | 196 | within 1e-09 | 0 | 0 | same |
| `mart_effort_steps` | 18 | 270 | within 1e-09 | 26 | 5.7e-15 | same |
| `mart_plan_in_use` | 170 | 2,380 | within 1e-09 | 304 | 6.1e-15 | same |
| `mart_refusals` | 122 | 1,952 | within 1e-09 | 0 | 0 | same |
| `mart_spend_by_run` | 18 | 216 | within 1e-09 | 0 | 0 | same |
| `mart_two_answers` | 19 | 228 | within 1e-09 | 0 | 0 | same |

19 of 19 marts pass, on 2,243,308 values of 81,602 rows. 578 values are not the same in every bit, and the largest relative difference is 1.2e-13.

The control: everything built from nothing a second time, and compared with the first build from nothing.
What differs here does not come from building in steps.

| Mart | Rows | Values | It must be | Values not the same in every bit | Largest relative difference | Result |
|---|---|---|---|---|---|---|
| `dim_arms` | 9 | 99 | the same in every value | 0 | 0 | same |
| `dim_menu_arms` | 12 | 60 | the same in every value | 0 | 0 | same |
| `dim_runs` | 18 | 180 | the same in every value | 0 | 0 | same |
| `dim_tasks` | 5,183 | 62,196 | the same in every value | 0 | 0 | same |
| `fct_answers` | 46,662 | 1,773,156 | the same in every value | 0 | 0 | same |
| `fct_bank_answers` | 25,915 | 362,810 | the same in every value | 0 | 0 | same |
| `fct_judge_verdicts` | 600 | 8,400 | the same in every value | 0 | 0 | same |
| `fct_public_test_runs` | 2,510 | 27,610 | the same in every value | 0 | 0 | same |
| `fct_spend` | 70 | 700 | the same in every value | 0 | 0 | same |
| `mart_arm_by_category` | 119 | 1,190 | within 1e-09 | 4 | 1.4e-16 | same |
| `mart_arm_pairs` | 63 | 567 | within 1e-09 | 0 | 0 | same |
| `mart_arm_summary` | 36 | 828 | within 1e-09 | 208 | 1.6e-14 | same |
| `mart_best_mix_budgets` | 30 | 270 | within 1e-09 | 27 | 5.3e-16 | same |
| `mart_best_mix_points` | 28 | 196 | within 1e-09 | 0 | 0 | same |
| `mart_effort_steps` | 18 | 270 | within 1e-09 | 51 | 2.3e-14 | same |
| `mart_plan_in_use` | 170 | 2,380 | within 1e-09 | 284 | 4.8e-15 | same |
| `mart_refusals` | 122 | 1,952 | within 1e-09 | 0 | 0 | same |
| `mart_spend_by_run` | 18 | 216 | within 1e-09 | 0 | 0 | same |
| `mart_two_answers` | 19 | 228 | within 1e-09 | 0 | 0 | same |

19 of 19 marts pass, on 2,243,308 values of 81,602 rows. 574 values are not the same in every bit, and the largest relative difference is 2.3e-14.

## Every section of `docs/live/NUMBERS.md`

The page of the live gates has 105 sections. 38 are rebuilt from the marts by a
parity check, 11 of them in part. The other 67 are not a
plain count, mean, or sum, and the table says why. A test fails if the page has a section that is not here.

| # | Section | What the warehouse does with it | What is left out |
|---|---|---|---|
| 1 | Graders | Rebuilt by P19 | Only the number of graded multiple-choice answers and of their tasks is rebuilt. The agreement of the grader as it is, without the cut-off rule, needs its grade of the cut-off answers, and no committed file holds that. The coding rows are on the 388 tasks of Gate 2A, and no committed file names them. The seconds and the size of the image are no counts of answers. |
| 2 | Pilot, LiveCodeBench | Rebuilt by P13 | Counts, shares and means are rebuilt. Medians and 95th percentiles are quantiles and are not. |
| 3 | Pilot, MMLU-Pro | Rebuilt by P13 | Counts, shares and means are rebuilt. Medians and 95th percentiles are quantiles and are not. |
| 4 | Every arm on only the tasks that `opus-med` answered | Rebuilt by P13 | Counts, shares and means are rebuilt. Medians and 95th percentiles are quantiles and are not. |
| 5 | Run-to-run noise: the same MMLU-Pro tasks asked twice | Rebuilt by P09 |  |
| 6 | Mistakes that the arms share | Rebuilt by P22 |  |
| 7 | Tasks where the benchmark is wrong | Not plain. It is about single tasks and their text, or it is read from the store that is not in git. |  |
| 8 | Latency | Not plain. It is a median or another quantile, or it bins tasks by one. |  |
| 9 | The bank's five models on the same tasks | Rebuilt by P18 |  |
| 10 | The judge check | Rebuilt by P20 |  |
| 11 | Spend | Rebuilt by P11 |  |
| 12 | Projected bill of Part B | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 13 | How precisely each sample size separates two arms | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 14 | Recommended plan for Part B | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 15 | The headline | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 16 | Spend of Gate 2B | Rebuilt by P11 |  |
| 17 | The stop rule on cost | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 18 | Checks of the run and of the analysis | Not plain. It holds yes and no of checks, and no count of answers. |  |
| 19 | Our graders on the bank's answers to every task in use | Rebuilt by P19 | Answers graded, cut-off answers, those of them that the bank scored 1, and the same score with the cut-off rule are rebuilt. The three rows of the grader without the cut-off rule need its grade of the cut-off answers, and no committed file holds that. |
| 20 | Refused answers, by prompt | Rebuilt by P10 |  |
| 21 | Refused in block 1 by subject, the bank's MMLU-Pro prompt | Rebuilt by P10 |  |
| 22 | Refused since the new prompt, task by task | Not plain. It is about single tasks and their text, or it is read from the store that is not in git. |  |
| 23 | The same calibration questions under both prompts: the bank's to ours | Rebuilt by P15 |  |
| 24 | The two arms that left the menu | Rebuilt by P10 |  |
| 25 | Refused coding answers, with and without thinking | Rebuilt by P10 |  |
| 26 | Calibration tasks, all five arms | Rebuilt by P14 | Counts, shares and means are rebuilt. Medians and 95th percentiles are quantiles and are not. |
| 27 | Single arms, Pooled | Rebuilt by P03 |  |
| 28 | Single arms, MMLU-Pro | Rebuilt by P03 |  |
| 29 | Single arms, LiveCodeBench | Rebuilt by P03 |  |
| 30 | The bank's five models on the same tasks | Rebuilt by P18 |  |
| 31 | Five Claude arms, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 32 | Five Claude arms, cold start | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 33 | One arm per Claude model, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 34 | The bank's five models, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 35 | All ten, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 36 | One arm per Claude model, cold start | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 37 | The bank's five models, cold start | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 38 | All ten, cold start | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 39 | Gain of the category router on every menu, points, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 40 | Five arms against one arm per model, at equal budget, points | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 41 | More effort inside one model, on the same tasks | Rebuilt by P16 |  |
| 42 | Run-to-run noise | Rebuilt by P09 |  |
| 43 | The oracle on one sample and on two, Pooled | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 44 | The oracle on one sample and on two, MMLU-Pro | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 45 | The oracle on one sample and on two, LiveCodeBench | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 46 | Gain by the number of graded tasks, pooled, points | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 47 | Half the width of the headline's interval, by the number of MMLU-Pro tasks | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 48 | Planned against delivered quality, Pooled | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 49 | Planned against delivered quality, MMLU-Pro | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 50 | Planned against delivered quality, LiveCodeBench | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 51 | Quality by category, and where the category router sends each one | Rebuilt by P05 | Quality and cost by category are rebuilt. Where the router sends a category comes from fitted tasks. |
| 52 | List cost per task by category | Rebuilt by P05 |  |
| 53 | The bank's models at 50% of `deepseek-v4-pro`'s cost, gain in points | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 54 | Sensitivity of the gain, category router, points | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 55 | What the token limit took | Rebuilt by P17 |  |
| 56 | The shadow price of the budget, category router | Not plain. It is a price from a linear program. |  |
| 57 | The three numbers | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 58 | Seven arms on the same tasks, Pooled | Rebuilt by P04 |  |
| 59 | Seven arms on the same tasks, MMLU-Pro | Rebuilt by P04 |  |
| 60 | Seven arms on the same tasks, LiveCodeBench | Rebuilt by P04 |  |
| 61 | Each new arm against `opus-xhigh` on the same tasks | Rebuilt by P06 | The difference, the counts and the costs are rebuilt. The interval is a bootstrap and is not. |
| 62 | Every effort step of every model | Rebuilt by P06 | The difference, the counts and the costs are rebuilt. The interval is a bootstrap and is not. |
| 63 | The shadow price of the budget, category router, the five arms of Gate 2B | Not plain. It is a price from a linear program. |  |
| 64 | The shadow price of the budget, category router, the wide menu | Not plain. It is a price from a linear program. |  |
| 65 | What the new arms add at equal budget: `wide` minus `claude5`, points | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 66 | Routers against the best mix, the wide menu, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 67 | Routers against the best mix, the five arms of Gate 2B, 60 splits | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 68 | Quality by category on the wide menu, and where the category router sends each one | Rebuilt by P05 | Quality and cost by category are rebuilt. Where the router sends a category comes from fitted tasks. |
| 69 | Planned against delivered quality, category router, wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 70 | The oracle on one sample and on two, pooled, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 71 | The oracle on one sample and on two, pooled, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 72 | Run-to-run noise of the new arms: the same tasks asked twice | Rebuilt by P09 |  |
| 73 | The new arms on the calibration tasks | Rebuilt by P14 | Counts, shares and means are rebuilt. Medians and 95th percentiles are quantiles and are not. |
| 74 | Refused and cut-off answers of the new arms, by run | Rebuilt by P10 |  |
| 75 | The money rule after the calibration | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 76 | The money rule after block 1 of the main run | Not plain. It is a projection or a rule about money or sample size, made before the answers existed. |  |
| 77 | Spend of Gate 2C | Rebuilt by P11 |  |
| 78 | The saving at equal quality, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 79 | The saving at equal quality, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 80 | The public tests on the probes' code | Rebuilt by P21 |  |
| 81 | Every policy minus the category router, points, Pooled, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 82 | The escalation router at every budget, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 83 | Every policy minus the category router, points, MMLU-Pro, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 84 | Every policy minus the category router, points, LiveCodeBench, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 85 | One price set on the fitted side: quality, and what was spent, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 86 | How good the guesses are on held-out tasks, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 87 | Reliability of "the probe is right", logistic regression | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 88 | Keeping the probe's answer with at most 5% wrong, at 95% confidence, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 89 | The escalation router minus the category router by the share of tasks fitted, pooled, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 90 | The policy scored on second answers, minus the category router on the same answers, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 91 | The ceiling: an oracle on first answers, scored on second answers, pooled, the five arms of Gate 2B | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 92 | Tasks by the probe's thinking length, MMLU-Pro | Not plain. It is a median or another quantile, or it bins tasks by one. |  |
| 93 | Tasks by the probe's thinking length, LiveCodeBench | Not plain. It is a median or another quantile, or it bins tasks by one. |  |
| 94 | Asking the probe twice: when its two answers differ | Rebuilt by P23 |  |
| 95 | Every policy minus the category router, points, Pooled, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 96 | The escalation router at every budget, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 97 | Every policy minus the category router, points, MMLU-Pro, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 98 | Every policy minus the category router, points, LiveCodeBench, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 99 | One price set on the fitted side: quality, and what was spent, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 100 | How good the guesses are on held-out tasks, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 101 | Keeping the probe's answer with at most 5% wrong, at 95% confidence, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 102 | The escalation router minus the category router by the share of tasks fitted, pooled, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 103 | The policy scored on second answers, minus the category router on the same answers, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 104 | The ceiling: an oracle on first answers, scored on second answers, pooled, the wide menu | Not plain. It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a gain or a saving, and no mart reports one. |  |
| 105 | Checks of the run and of the analysis | Not plain. It holds yes and no of checks, and no count of answers. |  |

Checks without a section on that page:

| Check | Why |
|---|---|
| P01 | A check of the warehouse itself: the fact holds every row of the three score files. |
| P02 | A check of the warehouse itself: the dimensions hold the task list and the config. |
| P07 | The best mix on all tasks. The reports draw it on held-out tasks, so the page has no table of it. |
| P08 | How often two arms are right on the same task. The reports have no table of it. |
| P12 | The category plan on all tasks, in sample. The reports show it only beside the quality by category. |
