# Gate 1 walkthrough

This is for you, Shaurya. It explains what Gate 1 built and why, in plain words, and ends with questions a professor or interviewer is likely to ask, with short answers. Every result comes from a file in `results/`. The source is given as `file: key`, and the same numbers appear in `docs/ee608/NUMBERS.md`.

## 1. The problem in one paragraph

Several language models can answer the same query. Strong models answer better and cost more. For a set of queries, we choose a model for each one so that the mean quality is as high as possible and the mean cost per query stays within a budget `B`. We have a quality score `q_ij` and a cost `c_ij` for every query `i` and model `j`. These are true values for the hindsight "oracle", and predictions for a real router.

## 2. The model, and why it is easy to trust

Let `x_ij` be the share of query `i` sent to model `j`. Maximize the mean quality `(1/N) sum q_ij x_ij`, subject to `sum_j x_ij = 1` for every query, the budget `(1/N) sum c_ij x_ij <= B`, and `x_ij >= 0`.

- Everything is linear, so it is a linear program, and a linear program is a convex problem.
- The feasible set is a product of simplices (one per query) cut by one half-space. It is a closed, bounded polytope. It is non-empty exactly when the budget covers the cheapest plan, `B >= (1/N) sum_i min_j c_ij`.
- A continuous function on a non-empty compact set attains its maximum (Weierstrass), so an optimum exists.
- For a linear program the KKT conditions are necessary and sufficient, and strong duality holds. So a plan that passes a KKT check is optimal, whichever solver produced it.

## 3. The price: a dual in one variable

Move the budget into the objective with a multiplier `lam >= 0`, the price of one unit of mean cost in units of quality. The dual function is

```
phi(lam) = lam * B + (1/N) * sum_i max_j (q_ij - lam * c_ij)
```

For a fixed price the problem splits by query: each query goes to the model with the largest `q_ij - lam * c_ij`, and ties go to the cheaper model. That is the closed-form rule. `phi` is convex and piecewise linear in one variable, and `B - (mean cost of the rule's plan)` is a subgradient. Raising the price never makes a query switch to a more expensive model, so the plan's cost never rises as the price rises. Bisection on the price finds the smallest price whose plan fits the budget.

The optimal price `lam*` is the shadow price of the budget: the extra mean quality from one more unit of budget, which is the slope of the optimal-quality curve `f*(B)`. Where that curve has a kink, any price between the two slopes is optimal, so different solvers can return different prices and all be right.

Only one constraint couples the queries, so a basic optimal plan splits at most one query between two models. Sending that query to its cheaper option keeps the plan within budget and loses at most `1/N` of mean quality. With `K` binding traffic caps the bound becomes `1 + K` split queries.

Prices are reported in two units. Normalized costs are divided by the reference model's mean cost (GPT-4 on RouterBench). With task-type predictions on 3,000 queries, the normalized price runs from 0.170 at a 25% budget to 12.519 at 2%, while the same prices per raw dollar run from 51.27 to 3,780 (`duality: rows[kind=task-mean,budget_fraction=...]/price_highs` and `.../price_highs_raw`). The normalized units keep step sizes and tolerances in a sensible range.

## 4. Five solvers, one answer

| Method | What it shows |
|---|---|
| HiGHS (SciPy `linprog`) | The standard answer, with all dual values. |
| Clarabel through CVXPY | An independent interior-point code agrees. |
| Bisection on `phi` with tie fill | The closed-form dual rule is exact and fast. |
| Projected subgradient, written by hand | The course method works, and its step size depends on units. |
| Log barrier with Newton steps, written by hand | The central path reaches the same optimum. |

On 24 instances (200 to 3,000 queries, budgets 2% to 25% of GPT-4's cost), bisection matches HiGHS to 3.9e-14 in objective and Clarabel to 2.1e-08 (`solver_agreement: summary/bisection/max_abs_objective_minus_highs`, `summary/clarabel/max_abs_objective_minus_highs`). Every LP solution passes the KKT check at tolerance 1e-6 (`solver_agreement: summary/all_lp_solutions_pass_kkt`).

## 5. The other checks

- **Weak and strong duality.** `phi(lam)` is never below the optimum at any of 825 prices per instance, and equals it at `lam*` up to 3.9e-14 (`duality: summary/prices_checked_per_instance`, `summary/max_abs_strong_gap`).
- **Brute force.** On 1,920 tiny instances, every one-model-per-query plan is enumerated. The LP is never beaten, and rounding never loses a whole query: the largest loss was 0.986 of a query (`brute_force: summary/tiny_instances`, `summary/violations`, `summary/max_rounding_loss_queries`). The plain rule without tie fill can fall short by up to 2.59 queries when many queries tie (`brute_force: summary/max_rule_gap_queries`). That is why bisection adds a tie fill.
- **Random instances.** 400 seeded instances confirm that the plan's cost never rises with the price and that split counts stay within `1` or `1 + K` (`random_properties: summary/instances`, `summary/monotone_violations`).
- **Sensitivity.** The shadow price matches a finite-difference slope of `f*(B)` to a relative error of 3.2e-12 where the curve is smooth. At kinks the returned prices lie between the left and right slopes (`sensitivity: summary/max_closest_rel_error_where_budget_binds`, `summary/all_kink_prices_inside_interval`).
- **Infeasibility.** Budgets below the cheapest plan and caps that cannot absorb all traffic are caught with a message that says why (`infeasibility: summary/all_cases_correct`).

## 6. The barrier method in plain words

The barrier method replaces the inequalities with a penalty that blows up at the boundary. For a weight `t`, it minimizes `-t f(x) - sum log x_ij - log s(x)`, where `s` is the budget slack, keeping each query's shares summing to 1. The minimizer `x*(t)` is a point on the central path. Newton's method finds it, then `t` grows tenfold and Newton starts again from there.

Three facts make the path useful. The quality gap to the optimum is at most `m / t`, where `m` counts the inequalities. The number `1 / (t s)` is a valid price, and the dual function at that price is squeezed between the optimum and `f(x*(t)) + m / t`. On 50 queries and 4 models (`m` = 201), the path ends 7.4e-08 below the HiGHS optimum, and its price differs from `lam*` by a relative 4.9e-07 (`interior_point: summary/final_gap`, `summary/barrier_price_rel_diff`).

The gap settles at 0.736 times its bound. That is not luck. At a centre, each inequality contributes exactly `1/t` to the duality gap, which is why the bound is `m / t`. As `t` grows, the inequalities that are tight at the optimum keep contributing their `1/t` to the quality gap, and the others contribute nothing to it. Here 148 of the 201 are tight, and 148 / 201 = 0.736 (`interior_point: summary/vanishing/count`, `summary/predicted_gap_over_bound`).

The run stops at a gap bound of 1e-7 because of floating-point limits, not theory. Late in the run the budget slack is tiny, and the Newton step on the split query becomes a small difference of two large vectors. Rounding then pushed the plan off the constraint that each query's shares sum to 1, and the term `t f` magnified that error. Projecting each step back onto the constraint fixed the drift. Even so, on the instances tested the path stays accurate only down to a gap bound of 1e-8 or 1e-7 (`interior_point: limits`), so the default stops at 1e-7.

## 7. Data, and why it is handled carefully

- **RouterBench** has 11 models from 2023 with a quality score and a dollar cost for each prompt. The file is a pandas pickle, and loading a pickle can run code. The loader first lists every name the file would import, then refuses any import outside that exact list of 11 names (pandas and numpy classes, their pickling helpers, and `builtins.slice`). A test shows that a pickle calling `os.system` is rejected and never runs. The dataset card states no license, so the file is never redistributed. It is downloaded from Hugging Face and the paper is cited.
- **The LLM Routing Response Bank** has 5 models from 2026. Its task file is 4.1 GB, so it is streamed and only small fields are kept. It is under ODC-BY-4.0 terms with attribution.
- Every downloaded file is checked against a pinned hash and size, so a changed file stops the run.

## 8. From the optimizer to a router

The optimizer needs `q` and `c` for queries it has not seen. Gate 1 uses two predictors, both fitted on training queries only:

- **Task-type mean.** Predict a model's quality and cost on a query by its mean over training queries of the same task type.
- **Ridge regression on TF-IDF text.** Regularized least squares, `min ||Xw - y||^2 + alpha ||w||^2`, with the penalty chosen on a validation fold inside the training split.

A router is the dual rule applied to predictions. Sweeping the price traces a cost-quality frontier, scored with true quality and cost on held-out queries. The baselines are each single model, the best mix of two single models at each budget, and the oracle.

## 9. What the numbers say, with their uncertainty

- GPT-4 is the best single model on RouterBench's held-out queries: 78.3% quality at $0.00330 per query (`reproduction: routerbench_single_models/gpt-4-1106-preview`).
- At 25% of GPT-4's cost, the task-type router reaches 75.4% (mean of 5 split seeds, standard deviation 0.16 points), 7.7 points above the best mix of single models (`frontier_routerbench: seed_spread/task-mean/quality_at_25pct`, `seed_spread/task-mean/gain_over_single_mix_at_25pct/mean`). This is the most stable headline.
- Matching GPT-4's quality costs 30.4% less on the primary split, with a bootstrap 95% interval of 20.6% to 43.0% (`bootstrap_routerbench: stats/task-mean/saving_at_reference_quality_pct`). Across the five split seeds it ranges from 22.0% to 35.9% (`frontier_routerbench: seed_spread/task-mean/saving_at_reference_quality_pct/values`). So quote this saving with its interval, never as a single number.
- The oracle reaches 91.4% and could match GPT-4 for 97.8% less (`frontier_routerbench: primary/oracle/max_quality`, `primary/oracle/saving_at_reference_quality_pct`). That is the ceiling a perfect predictor would allow, and the gap to it is the case for a better predictor.
- On the response bank the models are closer. At 50% of DeepSeek V4 Pro's cost the family router gains 1.5 points over the best mix, but at the reference's full quality it usually costs more. It reaches that quality in 81.7% of the 60 splits, and in those splits the median saving is -5.4%, meaning it costs more than the reference (`bank: sixty_splits/family/gain_over_single_mix_at_50pct/mean`, `sixty_splits/family/saving_at_reference_quality_pct`).

## 10. The optimizer's curse

The optimizer picks, for each query, the model whose predicted trade-off looks best. Models whose quality was overestimated get picked more, so the plan promises more than it delivers. With plenty of fitting data the effect is small, for example +0.01 points for the response bank's family router over 60 splits. In the cold start, fitted on 256 calibration tasks, the category router promised 93.24% and delivered 86.07%, a gap of 7.2 points (`optimizers_curse: bank/sixty_splits/family/0.5/gap/mean`, `bank/cold_start/category/0.5`).

Two simple fixes were tested, each with a strength chosen on a validation fold: a lower confidence bound and shrinkage toward the global mean. Shrinkage brings the promise closer to the truth. For the ridge text router at a 5% budget it cuts the gap from 1.61 to 0.84 points. The lower confidence bound overshoots, so its plans promise less than they deliver, by 3.78 points there. Neither fix raises delivered quality. For that router and budget, both changed it by -0.13 points (`optimizers_curse: summary/ridge text+task/0.05/<base, shrink or lcb>/gap/mean` and `.../delivered_change/mean`).

## 11. Traffic caps

Caps limit each model's share of traffic. Each cap gets its own price `mu_j`, and the rule becomes `argmax_j (q_ij - lam c_ij - mu_j)`. Against a first-come-first-served greedy policy tuned to spend the same budget, the rounded LP plan wins at every budget and predictor tested. With task-type predictions it wins by 1.9 to 2.4 points (`caps: rows[predictor=task-mean,budget_fraction=...]/lp_rounded_minus_greedy_q`, `summary/lp_rounded_beats_greedy_everywhere`).

## 12. Numerical lessons

- **Units.** The diminishing step `a / sqrt(k)` has units of price. With `a = 1`, normalized costs reach a gap below 1e-6 in 36 iterations, while raw dollars still leave a gap of 0.112 after 5,000 (`numerics: subgradient[...]`). The Polyak step and `a = R / G` do not care about units.
- **Interior-point stopping.** With the objective and the budget written as means over queries, Clarabel's answers passed the KKT check on 18 of 24 instances. Written as sums, all 24 passed (`numerics: summary/clarabel_forms`). The likely reason is that its stopping test looks at the residuals of the rows as written, and dividing a row by `N` makes its residual smaller. The code writes sums.
- **Ties.** The feasibility code broke ties with a tiny epsilon in raw dollars. At price 0 that epsilon fell below the spacing of floating-point numbers near 1, so 3,469 queries were assigned differently from exact tie-breaking, and the plan at price 0 cost $0.000238 per query instead of $0.000231 (`numerics: tie_epsilon/...`). The oracle's best point did not move.
- **Barrier precision.** See section 6.

## 13. The eleven figures

Each PNG in `figures/` has a CSV beside it with the numbers it draws.

| Figure | What it shows | Deck section |
|---|---|---|
| `fig1_routerbench_frontier` | Cost against quality on RouterBench: single models, the best mix of single models, the task-type router and the oracle. | Major Conclusions |
| `fig2_bank_frontier` | The same on the response bank, where the models are closer together. | Major Conclusions |
| `fig3_dual_function` | `phi` against the price, convex and piecewise linear, with `lam*` marked at its minimum. | Proposed Solution |
| `fig4_subgradient` | Subgradient convergence on the task-type instance at budget 5% of GPT-4's cost: two step rules, and raw dollars against normalized units. | Proposed Solution |
| `fig5_shadow_price` | The price as the slope of the optimal-quality curve, falling as the budget grows. | Key Insights |
| `fig6_scaling` | LP time against dual time as the number of queries grows. | Proposed Solution |
| `fig7_optimizers_curse` | Planned against delivered quality for each predictor, before and after the two fixes. | Key Insights |
| `fig8_caps` | The capped LP against tuned greedy, and the cap prices. | Key Insights |
| `fig9_toy` | The toy instance: its four whole plans, the LP frontier and the two budgets. | Optimization Model |
| `fig10_central_path` | The barrier's gap and price along the central path. | Validating Solution |
| `fig11_toy_feasible_set` | The toy instance as a picture: the feasible plans in the plane of the strong model's two shares, both budget lines, lines of equal quality, and the best plan at each budget, which sits at a corner. | Optimization Model |

## 14. Likely questions and short answers

**Is this formulation new?** No. Budget-constrained routing with a Lagrangian dual appears in recent papers, including RouterBench (2024). The contribution here is a verified optimizer and an honest measurement of what it saves.

**Each query needs one model. Why solve an LP and not an integer program?** The LP relaxation is exact up to one query. With one coupling constraint, a basic optimal plan splits at most one query, and rounding it to the cheaper option loses at most `1/N` of mean quality. Brute force on 1,920 tiny instances confirms it.

**Why does an optimum exist, and why trust KKT?** The feasible set is a non-empty compact polytope and the objective is continuous (Weierstrass). The problem is a convex LP, so KKT is necessary and sufficient.

**What does the price mean?** It is the extra mean quality from one more unit of budget, the slope of the optimal-quality curve. A finite-difference check matches it to a relative error of 3.2e-12.

**Why did HiGHS and bisection return different prices on some budgets?** Those budgets sit at kinks of the curve, where a whole interval of prices is optimal. Both prices lie inside the interval. The toy instance at budget 11 shows this by hand.

**Why bisection if the course taught subgradient methods?** `phi` has one variable and its subgradient changes sign at `lam*`, so bisection on that sign halves the interval at every step, and the tie fill then makes the plan exactly optimal. The subgradient method is there to show the course method and its sensitivity to step size and units.

**How fast is the dual compared with an LP solver?** On the full held-out set (10,950 queries, budget 5%) the dual with bisection and tie fill is 637 times faster than HiGHS on this laptop (an Apple M3 Pro), and across all sizes and budgets the ratio runs from 23 to 637 (`scaling: rows[n=10950,budget_fraction=0.05]/highs_over_dual_exact`, `summary/speedup_range`). Each price costs one pass over the `N x M` table, and on the 3,000-query instance bisection reached a gap below 1e-6 in 12 steps (`numerics: subgradient[kind=task-mean,budget_fraction=0.05,units=normalized,step=bisection]/iterations_to_1e-6`).

**How do you know the savings are not overfit?** Predictors are fitted on training queries only and scored on held-out queries. Headline numbers come with bootstrap intervals and the spread over five split seeds, and the response bank uses 60 random splits.

**What is the optimizer's curse and did you fix it?** Choosing the best of noisy estimates is biased upward, so plans promise more than they deliver. Shrinkage narrows that gap and the lower confidence bound overshoots it, but neither raises delivered quality.

**Why stop the barrier at a gap of 1e-7?** Double precision. The curvature of the budget's barrier term grows like `t^2`, and the Newton step on the split query loses accuracy with it. On one of the instances tested, Newton cannot finish centring below a gap bound of 1e-7, and a point that is not centred gives a wrong price.

**Why is the gap a constant fraction of `m / t`?** At a centre each inequality contributes `1/t` to the duality gap. Only the inequalities tight at the optimum show up in the quality gap, and their share is 148 of 201.

**Why the restricted unpickler?** Unpickling can execute code. The loader allows only the 11 names the file needs, and a test proves a malicious pickle is refused.

**What would you improve next?** A better quality predictor with calibrated uncertainty, since the oracle shows a large gap. Then live evaluation of current models, which is the next gate.

## 15. Run it yourself

```
make test         # lint and every test
make ee608        # rerun every experiment, then rebuild results/, figures/ and NUMBERS.md
make submission   # build EE608_FinalProject_ssingh88_code.zip
```
