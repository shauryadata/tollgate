# Gate 2B walkthrough

This is for you, Shaurya. It explains what Gate 2B measured and why it was done this way, in plain words, and ends with questions an interviewer is likely to ask, with short answers. Every result comes from a file in `results/live/`. The source is given as `file: key`, and the same numbers appear in `docs/live/NUMBERS.md`.

## 1. The question and the answer

With current Claude arms, measured first-hand, does a router beat the best mix of single arms on tasks it has not seen, and by how much?

Yes, by 0.7 points, with a 95% interval from 0.2 to 1.2. That is at a quarter of what it costs to send every task to Opus (`routing: headline/at_25pct`). At half of that cost the gain is 1.2 points, from 0.6 to 1.7 (`routing: headline/at_50pct`).

In plain numbers: for a quarter of Opus's cost, the best mix of single arms gets 88.6% of the tasks right, and the router gets 89.4%. That is 7 more right answers in 1,000 for the same money. The gain is real and it is small. Say both.

Three more facts belong to an honest answer:

1. At 25%, most of the gain comes from knowing whether a task is coding or multiple choice. A router that knows nothing else gains 0.5 points. Inside each family alone, the data does not show a gain there (`routing: frontiers`).
2. With enough money for Opus everywhere, the router is worse than Opus everywhere, by 0.5 points.
3. With too few graded tasks, the router is no better than the mix, and it can be worse. It takes about 500 graded tasks before the gain at 25% is clear (`routing: learning_curve`).

## 2. What was collected

An arm is a model at one effort level. Five arms answered the same 4,967 tasks: 4,000 multiple-choice questions of MMLU-Pro and all 967 coding tasks of LiveCodeBench. 500 and 200 of them were asked a second time, to see how much luck is in a single answer. The graders are the ones that Gate 2A froze. No task had to be left out (`evaluation: tasks`).

| Arm | Right, pooled | List cost per task | Share of Opus's cost |
|---|---|---|---|
| `haiku-med` | 86.0% | $0.000230 | 4.2% |
| `haiku-high` | 86.1% | $0.000284 | 5.1% |
| `sonnet-low` | 89.2% | $0.00166 | 30.0% |
| `sonnet-med` | 89.6% | $0.00185 | 33.4% |
| `opus-xhigh` | 93.9% | $0.00553 | 100% |

The numbers are in `evaluation: single_arms`. The whole gate cost $42.24 of its $70 cap (`evaluation: spend/total`).

## 3. What happened on Dec 23

**The event.** The bank asks its MMLU-Pro questions with five worked examples, and its prompt ends with "Let's think step by step". On Dec 22 Claude got 1,280 such requests and refused 2. On Dec 23 the first 250 requests of the main run went well: 1 refusal. The rest of the first block went out three minutes later, and 759 of all 2,250 multiple-choice requests of that block came back refused. The harness stopped the run by itself, because a rule written before the run says that more than 2% refusals means that something has changed.

**What had changed.** Not our requests. Today's code rebuilds the requests of Dec 22 byte for byte. The refusals had the category `reasoning_extraction`. Anthropic has a safeguard against prompts that make a model write out its reasoning, because collected reasoning can be used to copy a model. A prompt that asks for step-by-step answers, sent thousands of times, looks exactly like that, whatever it is for.

**Why the prompt was changed and not worked around.** There were tempting ways to get the old answers after all: send refused requests again, try other wordings until one passes, or move to a model that refuses less. All of them treat the safeguard as an obstacle. The better question is what this project needs. It needs the letter, and nothing else. So the new prompt asks for one line with the letter and for no reasoning at all. There was one rewording, written down before it was sent, tested on 70 requests, and none was refused. If it had been refused, the gate would have stopped there. In the whole gate, 8 of 23,892 requests with the new prompt were refused. They hit two questions. One asks how a virus becomes more virulent, the other is a number-theory puzzle. The API's reasons were `bio` and `cryptanalysis`, so it was the subject and not the way of asking (`refusals_since`).

**What it did to the comparison with the bank.** The bank's five models answered the old prompt, with room to reason in the answer. Claude now answers another one. If Claude and a bank model differ on MMLU-Pro, the cause could be the model or the prompt, and nothing in the data can tell the two apart. So the menu with all ten options is reported on coding only, where everyone still gets the same prompt. The question of this gate does not suffer, because it compares Claude arms with Claude arms, and all of them got the same prompts.

**Two arms left the menu.** `haiku-off` has thinking switched off, so it works the problem out in its answer, and the safeguard caught 11 of its 242 coding answers in block 1. `haiku-low` was meant to take its place. It was refused on 3 of its first 50 coding answers, and a rule written before those answers existed said that this takes it out. The pattern behind both is simple. All 17 coding answers that were refused in this gate and the last one had no thinking in them, and none of the 2,158 with thinking was refused (`evaluation: refused_without_thinking`). When a model skips its thinking block, the reasoning lands in the answer. So five arms were left for the main run.

**What the change did to the answers.** The 128 calibration questions were asked under both prompts (`evaluation: prompts`). Without the written reasoning every arm scored a little lower, by 0.4 to 2.3 points. Every interval includes zero, so with 128 questions this could be chance. The cost fell to between a seventh and a third. That is why 4,000 questions fitted into a budget that was made for 1,500. The models did not think longer to make up for the missing text. Four of the five arms thought less than before.

## 4. Held-out tasks, and why there are 60 splits

A router learns from graded tasks. For each category it takes the mean quality and the mean cost of each arm, and nothing else. If it were then scored on the same tasks, it would look better than it is, because it has already adapted to the luck in those particular answers. So the tasks are divided. 30% of each family is used to fit the router. The other 70% is held out: the router never sees those scores, and only they count.

Which 30%? One draw could be lucky or unlucky. So the division is repeated 60 times with 60 different seeds, and the reported gain is the mean. The seeds are 0 to 59, the ones that Gate 1 used, so nobody could pick a good one.

60 splits are not 60 experiments. All of them cut up the same 4,967 tasks. How far they scatter tells you how much depends on the cut. It does not tell you what another set of tasks would have given. That is why the report calls it a spread and not an interval. The interval comes from section 7.

There is a second protocol, the **cold start**. The router is fitted on the 216 calibration tasks alone and scored on every evaluation task. That is the situation on the first day of a new service, when only a few graded tasks exist.

## 5. Why the baseline is the best mix of single arms

"Better than always using Sonnet" is a weak claim. A budget between two arms can be spent without knowing anything about the queries: send a random part of them to the dearer arm and the rest to the cheaper one. In a plot of quality against cost, that reaches every point on the straight line between the two arms. The best such line at each budget is the upper envelope of the arms. That is the best mix, and anyone can have it for free.

So the gain is the router's quality minus the best mix at the same cost. If it is zero, the router has learned nothing about the queries that pays.

The baseline even gets a small advantage. Its line is drawn through the arms' true means on the held-out tasks, while the router has to work with estimates from other tasks.

## 6. A weighted workload without a new solver

The bank's evaluation split holds 11,904 MMLU-Pro and 967 coding tasks. This gate bought 4,000 and 967. In a plain mean, coding would count for 19.5% of the traffic. In the bank it is 7.5%.

So every task gets a weight, 1.15 for MMLU-Pro and 0.39 for coding, and the mean weight is 1. The weighted problem is

    maximize   sum over i, j of  w_i q_ij x_ij
    subject to sum over i, j of  w_i c_ij x_ij  <=  budget,   each row of x sums to 1

Both sums are linear in `q` and `c`. So it is the same as multiplying task i's row of quality and of cost by `w_i` and handing the two tables to the solver of Gate 1, which knows nothing about weights.

Look at the dual rule to see why nothing else changes. At a price λ, task i goes to the arm with the largest `w_i q_ij - λ w_i c_ij`, which is `w_i (q_ij - λ c_ij)`. A positive factor does not change which arm is largest. So each task still picks the same arm at the same price. Only the sums change, and through them the price at which the budget is met. A test solves a weighted case with HiGHS, weights written out in the objective, and gets the same value.

## 7. What the interval says

The gain rests on 4,967 tasks. Another draw of tasks would have given another gain. The interval says how different it might have been.

**The bootstrap.** We cannot draw new tasks from the world, so we draw from the ones we have, with replacement. Some tasks come up twice and some not at all. Then everything is done again on that sample: split, fit, solve, score. After 1,000 such samples there are 1,000 gains, and their scatter stands in for the scatter that new tasks would cause.

**Why whole tasks are drawn.** One task carries ten numbers for quality and ten for cost, one per option. They belong together. A hard question is hard for all arms at once. If single answers were drawn instead, those ties would be broken, the arms would look independent, and the scatter of their difference would be wrong. The task is the unit that was sampled in the first place, so it is the unit that is drawn again. The two families are drawn apart, because their sizes were chosen and not random.

**Two details that turned out to matter.** Before any evaluation answer existed, the method was tried on made-up data where the true gain was known (`interval_check: summary`).

1. A task that is drawn twice has two copies. If one copy lands on the fitted side and the other on the held-out side, the router is scored on a task that it has seen. The plain bootstrap does this. On data with nothing to route on, it claimed a gain in 30% of the cases, and in 72% of the cases in one of the made-up worlds. Now all copies of a task stay on one side, and the false claims are gone.
2. A sample drawn with replacement holds only about 63% of the different tasks. Its routers learn from fewer tasks, so they are weaker than the real one, and their gains lie too low. How far the samples scatter is right, but where they lie is not. So the interval is moved until the mean of the samples sits on the estimate. With that, it covered the truth in 93% to 98% of the made-up datasets, where 95% is the goal. Without it, coverage was 52% to 72%.

The report gives the unmoved percentiles next to the interval, so that nothing is hidden.

## 8. The optimizer's curse in these results

The solver takes the estimates as they are. For each category it picks the arm that looks best for the money. An estimate from a few tasks is partly luck, and the pick tends to go to the arm that was lucky. So the plan promises more than it delivers. That is the optimizer's curse. The solver is not wrong. It did exactly what the estimates said.

At 25% of Opus's cost the category router promises 90.9% and delivers 89.2%, a gap of 1.7 points. Fitted on the 216 calibration tasks alone, it promises 95.9% and delivers 88.7%, a gap of 7.2 points (`routing: optimizers_curse`). There it knows each subject from about 9 questions. Several arms get all 9 right, and the cheapest of them wins.

The curse also explains why the router loses when there is money for Opus everywhere. The best plan would be Opus everywhere. But in some subjects a cheaper arm looked just as good on the fitted tasks. The router believes it, saves money that nobody asked it to save, and loses half a point.

Two things follow. A planned quality is never reported as a result, only the delivered one. And the curse is a matter of data: more graded tasks make the estimates honest, and the gap closes.

## 9. Why an oracle built on one sample overstates what is possible

The oracle knows how every arm did on every task and sends each task to the cheapest arm that got it right. No real router can do that, so it is a ceiling.

But it was built on one answer per task. Say an arm is right on a certain question six times out of ten. One answer shows either right or wrong, by chance. The oracle looks at all arms and takes one whose coin landed well. Ask again, and that luck is gone.

So some tasks were asked twice. The oracle was built on the first answers and then scored on the second ones.

On the 828 tasks that every arm answered twice, the oracle gets 96.1% right at 25% of Opus's cost. The same choices get 91.0% when they are scored on the second answers (`routing: two_samples`). So 5.1 of its points were luck. At half of Opus's cost, what is left is no longer measurably better than the best mix.

The router loses 1.9 points in the same test, and the best mix loses 0.8 of them too, because the second answers were a little worse overall. The router loses less than the oracle because it never looks at a single answer. It works with means over a whole category, where the coin flips cancel.

## 10. What effort changes, and what it does not

Effort is a setting that tells the model how much work to put in. It is not a promise. At every level the model decides for itself whether to open a thinking block at all.

What it changed here (`evaluation: effort`): the models thought more often. Haiku opened a thinking block in 72% of its multiple-choice answers at medium effort and in 88% at high effort. The price went up at every step, by 6% to 25%.

What it did not change is quality, as far as 4,967 tasks can tell. At high effort Haiku got 87 questions right that it had missed at medium effort, and missed 88 that it had got right. On coding, high effort looks 1.3 points better, but the interval goes from -0.1 to 2.8. Sonnet's two levels cannot be told apart either.

So a second effort level is not really a new option for the router. A menu with one arm per model gains as much as all five (`routing: more_arms`).

## 11. Why the plan was committed before the answers existed

There are many ways to cut this data. Three menus on three workloads and one menu on one workload make ten cases. With two protocols, two routers, and five budgets that is 200 gains. If there were nothing to find, some of them would still look convincing by chance. Someone who picks the headline after seeing them all will pick a good one, without meaning to.

So one number was named as the headline in `docs/live/ANALYSIS-PLAN-2B.md`: the category router, all Claude arms, pooled workload, 25% of the cost of `opus-xhigh`, 60 splits. The plan also says how the interval is made and what counts as "no gain". It was committed together with the code that carries it out. The commit is older than the first evaluation request, and the ledger and the git history prove it. The other results are all reported, as background.

The plan was changed twice, both times on Dec 23. That is allowed if two things hold: the change is written down before the new answers exist, and it was not made because of a result. Both hold. The first amendment is commit `6e4ee3a` (section 3). It was decided from refusal counts and costs, and nobody had looked at a quality number of block 1. The second is commit `6480ea7`. You raised the multiple-choice tasks from 1,500 to 4,000, because the new prompt had made them so much cheaper. That was decided from the projected cost, before the first evaluation answer to the new prompt existed. The headline, the budgets, the routers, and the interval stayed as they were.

The code was tried on made-up data first. That is how the two problems of section 7 were found while it was still free to change the method.

## 12. Why the broken tasks stayed in

Some benchmark tasks punish right answers. The statement accepts any valid answer while the grader compares with one, or a test is damaged. Rules on the task's text found 24 of them in the tasks in use. Two more were found in Gate 2A by looking at answers.

They stay in every result, for three reasons.

1. All arms get the same tasks. A broken one hurts them alike, so it lowers every quality a little and moves a difference hardly at all.
2. The bank's scores contain them. Dropping them would end the comparison with the bank.
3. The tasks that catch your eye are the ones your favourite arm failed. Dropping those is a quiet way of choosing the result.

So the list was made from the text alone, before any evaluation answer, and the headline is given once more without the listed tasks. Without them it is 0.7 points [0.3, 1.2], and with them 0.7 [0.2, 1.2] (`routing: sensitivity`).

## 13. What the shadow price means in dollars

The problem has one constraint on money. Its dual variable λ says how much the best quality rises when the budget per task rises by one dollar. That is the shadow price.

It is easier to read the other way round. 1/λ is what one more right answer costs at that budget.

At 25% of Opus's cost one more right answer costs 5 cents, and at 50% it costs 9 cents (`routing: shadow_prices`). In coding alone it is 28 and 40 cents. The cheap arms already get 90% of the coding tasks right, and a coding answer from Opus costs almost four times as much as a multiple-choice answer.

That difference is what the family router lives on. A dollar buys more right answers in multiple choice, so it answers the coding tasks cheaply and spends the money on the questions.

That is the number to hold against what a right answer is worth to you. If a wrong answer costs more than that, the budget is too small. If it costs less, the budget is too large. The price rises with the budget, because the cheap improvements are bought first.

## 14. Questions you may be asked

**Does your router beat the best mix of models?** Yes, by 0.7 points [0.2, 1.2] at a quarter of the cost of always using Opus, on tasks it had not seen. That is 7 more right answers in 1,000 for the same money. It is a small gain.

**What is a held-out split, and why 60 of them?** The router learns from 30% of the tasks and is scored on the other 70%. One cut could be lucky, so I average over 60 fixed ones. They show how much depends on the cut. They are not 60 experiments.

**Why compare with a mix and not with one model?** Because anyone can split traffic between two models at random. That already reaches every point on the line between them. Only what lies above the line is worth calling routing.

**Your sample is not the bank's traffic. How do you correct for that?** Each task gets a weight. Multiplying its row of quality and cost by the weight gives the weighted problem, and the same solver takes it. The weight does not change which arm a task picks at a given price.

**What does the interval mean, and why do you draw whole tasks?** It says how much the gain would move with another set of tasks. A task carries the results of all arms, and they belong together, because a hard question is hard for everyone. Drawing single answers would break that tie.

**What went wrong with the plain bootstrap?** A task that is drawn twice can land on both sides of the split. Then the router is scored on a task it has seen. On made-up data without any gain, that claimed one in 30% of the cases. I keep all copies on one side.

**Where do you see the optimizer's curse?** The plan promises 90.9% and delivers 89.2%. With only 216 graded tasks it promises 95.9% and delivers 88.7%. The solver picks what looks best, and what looks best is partly luck.

**How far are you from the best possible router?** Nobody can say from one answer per task. The oracle gets 96.1%, but only 91.0% when the same choices are scored on second answers. Most of the distance is luck.

**Does more effort help?** It made the models think more often and cost 6% to 25% more. I could not measure a gain in quality at any step.

**Why write the plan down first?** This data gives 200 gains, and a few of them would look good by chance. I named one as the headline before I had the answers, so I could not choose the nicest one afterwards.

**You know that some tasks are broken. Why keep them?** They hurt all arms alike. Dropping the ones I happened to notice would be a way of choosing the result. Without them the headline is the same.

**What does the shadow price tell a manager?** What one more right answer costs at today's budget: 5 cents at 25%, 9 cents at 50%. If a wrong answer costs the company more than that, the budget is too small.

**What happened on Dec 23?** Anthropic's safeguards began to refuse the bank's step-by-step prompt, 759 of 2,250 requests in one block. My rule stopped the run. I needed the letter and not the reasoning, so I asked for the letter only, once, and did not look for wordings that slip through. The price is that Claude and the bank's models can no longer be compared on multiple choice.

**When would you not use this router?** With fewer than about 500 graded tasks, and with enough money for the best model everywhere. In both cases the simple choice is at least as good.
