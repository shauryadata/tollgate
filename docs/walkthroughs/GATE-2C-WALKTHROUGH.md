# Gate 2C walkthrough

This is for you, Shaurya. It explains what Gate 2C measured and why it was done this way, in plain words, and ends with questions an interviewer is likely to ask, with short answers. Every result comes from a file in `results/live/`. The source is given as `file: key`, and the same numbers appear in `docs/live/NUMBERS.md`.

## 1. Three questions and three answers

Gate 2B showed that a router beats the best mix of single arms by 0.7 points at a quarter of Opus's cost. Gate 2C asks three things that a person who pays an API bill would ask next. Each got one number, fixed in `docs/live/ANALYSIS-PLAN-2C.md` before its data was read.

**A. Does Opus need `xhigh` effort on these tasks?** At a quarter of Opus's cost, no. Putting Opus at `low` and `medium` effort on the menu changes the best mix of single arms by 0.00 points, with a 95% interval from -0.03 to 0.15 (`effort: number`). At half of Opus's cost it adds 0.65 points, from 0.43 to 0.92 (`effort: at_50pct`). The two cheaper Opus arms cost about 70% of `opus-xhigh` and get 0.6 to 0.8 points fewer right. So `xhigh` buys a little quality for a lot of money, and it is worth it only when the budget is close to Opus's own cost.

**B. What is the router worth in money?** At the quality that the category router reaches for 25% of Opus's cost, it is 19.4% cheaper than the best mix of single arms, with a 95% interval from 6.0% to 32.9% (`saving: number`). The mix has to pay 31.2% of Opus's cost for that quality. At the 50% budget the saving is 26.2%, from 15.5% to 34.2% (`saving: at_50pct`). This is Gate 2B's result in other units. It was added after that result was known, so it is no new evidence.

**C. Can the cheap call say when to escalate?** A little, and mostly on coding. A router that asks `haiku-med` first and then decides from that answer's own signals gains 0.37 points over the category router at 25%, from 0.05 to 0.73 (`escalation: number`). At 50% it gains 0.10 points, from -0.21 to 0.41, which is no measured gain (`escalation: at_50pct`). This was not a blind test. The likely answer was known roughly before the plan was written.

## 2. What effort is

A model with thinking spends tokens on working a problem out before it answers. Those thinking tokens are billed as output tokens. Effort is the setting that says how much of that the model should do: `low`, `medium`, `high`, `xhigh`, `max`. It is one field in the request, `output_config.effort`, and nothing else in the request changes.

Effort is not a fixed amount. The model still decides for each request whether to think at all and for how long. A low effort makes it think on fewer requests and more briefly. So the same model at another effort is another arm: another quality and another cost on the same tasks.

Gate 2B had Opus only at `xhigh`. Gate 2C bought two more arms, `opus-low` and `opus-med`, on the same 4,967 tasks with the same prompts, byte for byte. Only the effort differs. The harness checked every prompt against the stored fingerprints before sending.

What was collected: 12,028 answers for $32.49 of a $50 cap (`effort: spend`). First six single requests to check the accounting. Then both arms on the 216 calibration tasks, to price them. Then all 4,967 evaluation tasks in four blocks, and a second answer on 700 of them. Four answers were refused, on two questions that Gate 2B's arms were refused on too. None was cut off.

What lower effort did in practice: Opus thought less often. On MMLU-Pro `opus-low` thought on 31% of the tasks and `opus-xhigh` on 63%. On coding it was 3.5% against 23% (`effort: arms`).

## 3. Part A in detail

**Seven arms on the same tasks.** Pooled over both families, `opus-low` gets 93.1% right, `opus-med` 93.3%, and `opus-xhigh` 93.9%. They cost 68%, 71%, and 100% of `opus-xhigh` (`effort: arms`). Sonnet sits at 89% to 90% for about a third of the cost, Haiku at 86% for about a twentieth.

**Each new arm against `opus-xhigh`.** Both arms answered the same tasks, so the comparison is made task by task. That removes the luck of which tasks were drawn, and it is why a gap of under one point can be measured at all. `opus-low` is 0.83 points lower, from -1.22 to -0.41. `opus-med` is 0.58 points lower, from -1.00 to -0.18 (`effort: against_reference`).

Two different questions can be asked of such an interval, and the plan fixed both before the data:

1. Does it exclude zero? Then the arm is measurably different. Both do. Lower effort costs quality.
2. Does it lie above -1.0? Then the arm is shown to be within one point. Neither does. The lower ends are -1.22 and -1.004. One point was the margin the plan called small enough not to matter.

So the honest sentence is: the cheaper Opus arms are a little worse, and the data cannot promise that "a little" is under one point.

**Is a step in effort worth its price?** Take the step from `opus-med` to `opus-xhigh` on every task. It costs $0.0016 more per task and gets 0.58 more answers right in 100. Divide one by the other: one more right answer costs $0.28 (`effort: steps`). Now ask what the best mix pays for one more right answer at a given budget. That is the shadow price, the price of the budget constraint in Gate 1's linear program. With seven arms it is $0.04 at 25%, $0.14 at 50%, and $0.41 at 75% (`effort: shadow_prices`). A step is worth taking only where it is the cheaper way to a right answer. So `xhigh` earns its price at 75% and above, and not below. The other three steps, Haiku `med` to `high`, Sonnet `low` to `med`, and Opus `low` to `med`, show no measured gain at all.

**The number, and why it is zero at 25%.** The plan named one number: the best mix of the seven arms minus the best mix of the five, at 25%. Picture the line of the best mix again. At a quarter of Opus's cost it runs between Haiku and Sonnet. An Opus arm at 68% of the cost is far to the right of that stretch, so adding it changes nothing there: 0.00 points. Further right it does. Between Sonnet and `opus-xhigh` the old line was long and flat, and the new arms put a corner above it. The mix gains 0.65 points at 50% and 1.15 points at 75% (`effort: menu_difference`).

This number can never be negative. The best mix is picked with hindsight from the menu, and a larger menu still holds every arm of the smaller one. The plan says so, and it is why the routers are reported beside it. A router is fitted on one side and scored on the other, so more arms can hurt it.

**What the cheaper arms did for the router.** They helped it at 25%, where they did nothing for the mix. With seven arms the category router gets 90.2% right at a quarter of Opus's cost, 1.60 points over the best mix, from 1.04 to 2.14. With five arms it was 0.71 points (`effort: frontiers`). The router can do what a mix cannot: send law and psychology to Opus at low effort, keep math and coding on Haiku, and pay for the first with what it saves on the second (`effort: picks`).

**So does Opus need `xhigh`?** For the last 0.6 points, yes. For most budgets, no: the same money buys more right answers elsewhere.

## 4. Cost at equal quality, and why it is the same result as points at equal cost

Draw quality against cost. The best mix of single arms is a line from arm to arm. The router is a curve that lies above that line.

- **Points at equal cost** is the vertical distance. Stand at one cost, say 25% of Opus's cost, and read both: the mix gets 88.6% right, the router 89.4%. That is Gate 2B's 0.7 points.
- **Cost at equal quality** is the horizontal distance. Stand at one quality, 89.4%, and read both: the router pays 25%, the mix has to go further right, to 31.2%. Saving = 1 - 25 / 31.2 = 19.4%. (The reported saving is the mean of that ratio over the 60 splits, so it can differ a little from the ratio of the means.)

Both read the same two curves, on the same held-out tasks, in the same 60 splits. Neither holds information that the other lacks. That is why part B is called the same result in other units, and why it is marked as added after the result was known.

Why does a gain that sounds small become a saving that sounds large? Because the mix's line is flat. To get 0.7 points more, the mix must move traffic from an arm that costs 5% of Opus to one that costs 30% or 100%. Quality rises slowly along that line and cost rises fast. A small step up is a long way to the right.

Three things to keep in mind when you say the number:

1. The saving is against the best mix at the same quality. It is not a saving against always using Opus. Against Opus everywhere, any budget below 100% is cheaper by definition, and worse.
2. The interval is wide, 6% to 33%. A ratio of two costs is less steady than a difference of two qualities, because the flat line turns a small change in quality into a large change in cost.
3. In coding alone the data shows no saving. The intervals there run from far below zero to far above (`saving: rows`). Most of the saving comes from telling coding and multiple choice apart, as in Gate 2B.

With enough money for Opus everywhere the saving is 4.2%, from -3.2% to 11.0%, although the gain in points there is negative. This is no contradiction. The router's own curve ends at 89% of Opus's cost, below the budget, so it is compared at what it really pays.

**With seven arms** the same reading gives a larger saving (`effort: frontiers`, menu `wide`). At the 25% budget the category router is 36.2% cheaper than the best mix at equal quality, from 24.8% to 44.8%. The mix needs 39.2% of Opus's cost for what the router reaches at 25%. At 50% the saving is 19.5%, from 13.3% to 25.2%. From 75% on it saves nothing. This part is new data, because the two cheaper Opus arms were bought in this gate. The way of reading it is still part B's.

## 5. What escalation is

The category router decides before it has seen any answer. It knows the kind of task and nothing else.

An escalation router asks a cheap model first. Here that is `haiku-med`, the probe. Then it looks at what came back and decides: keep this answer, or pay a stronger arm as well and take that arm's answer. The probe is paid on every task, also when its answer is thrown away. So escalation starts with a handicap: it has to earn back the probe's cost.

**What it may look at.** Only things a real service would have at that moment: how many tokens the probe spent on thinking, on its answer, and on reading; whether it thought at all; whether the answer was cut off; whether a letter or a code block could be read; the family and the category. For coding there is one more: the example tests that every task shows in its own prompt are run on the probe's code. Whether the answer is right is never a signal. The hidden tests are never used.

**How it decides.** On the fitted 30% of the tasks, one small model per arm learns "how likely is this arm right on a task whose probe answer looks like this", and another learns what the arm will cost. Then the rule of Gate 1 applies, task by task: take the option with the largest predicted quality minus price times predicted added cost. A higher price of money means fewer escalations. The primary predictor is a logistic regression. It was named as primary in the plan, so that the best of several could not be picked afterwards.

**What it is compared with.** The category router of Gate 2B, which pays no probe. Both are scored in the same way on the same held-out tasks.

**The controls.** A result like "+0.4 points" is only worth something next to what comes out when there is nothing to find (`escalation: policies`, pooled, at 25%):

| Policy | Points over the category router |
|---|---|
| Escalation router | +0.37 |
| Category router with the probe paid and not used | -0.24 |
| The same router with every task's signals swapped for another task's | -0.33 |
| The same plans with the tasks picked at random | -1.21 |

So paying the probe costs a quarter of a point by itself. The signals win that back and 0.4 points more. Shuffled signals win nothing back, which says that the gain comes from the signals and not from the method having more plans to choose from.

**Where the gain is.** In coding the router gains 1.6 points at 25%, from 0.6 to 2.6. In multiple choice it gains 0.4, from 0.0 to 0.7 (`escalation: policies`). The reason is the example tests. Code that fails a test that the task itself shows is wrong for certain, and that is cheap to find out. A multiple-choice answer carries no such check. All that is left there is how long the probe thought.

**The other predictors** are reported with their spread and without an interval. Gradient boosting and a plain table by thinking level gain nothing at 25%. Two probes gain 0.45 points. None of them is "the result".

**With seven arms to escalate to** the answer is the same (`escalation_wide: number`). The escalation router gains 0.36 points over the category router at 25%, from 0.02 to 0.74, and 0.12 points at 50%, from -0.14 to 0.42. The three controls lose again: -0.31, -0.43, and -1.58 points. More arms to send a task to did not make the probe's signals say more. What limits escalation is how well the probe's answer tells right from wrong, and the menu does not change that.

## 6. AUC, the Brier score, and a reliability table

The router is only as good as its guesses. Three things measure a guess of the form "this answer is right with chance p". All are computed on held-out tasks (`escalation: prediction`).

**AUC** asks whether the guesses are in the right order. Take one answer that was right and one that was wrong, at random. AUC is the chance that the right one got the higher guess. 0.5 is a coin, 1.0 is perfect. For "the probe is right":

| | From the category alone | With the probe's signals |
|---|---|---|
| Coding | 0.74 | 0.92 |
| Multiple choice | 0.62 | 0.76 |

So the signals do say something, and far more in coding. AUC says nothing about whether the numbers themselves are right. Guesses of 0.51 and 0.52 can have a perfect order.

**The Brier score** is the mean of (guess - outcome) squared, where the outcome is 1 for right and 0 for wrong. Lower is better. It punishes both a wrong order and wrong numbers. Always guessing the base rate of a 90% task gives 0.09. For the probe in coding the score falls from 0.085 with the category alone to 0.034 with the signals. In multiple choice it falls from 0.121 to 0.107.

**A reliability table** checks the numbers directly. Put all guesses between 0.8 and 0.9 in one bin and count how many of those answers were right. If the guesses are honest, about 85% were. In multiple choice the table is close to that in every bin with many answers: guesses of 55% were right 54% of the time, guesses of 95% were right 94.5% of the time. In coding the low bins are sharper than the guess: 2,644 held-out answers got a guess below 40%, and none of them was right. Those are the answers that failed an example test.

**The cost guess** matters as much, because the rule weighs quality against cost. It is poor for the strong arm. The error of the guessed cost of an Opus answer is 57% of its mean cost in multiple choice and 24% in coding. The probe's signals say how hard a task was for the probe. They say less about how long Opus will think.

## 7. What the binomial bound guarantees, and what it does not

A different promise from "better on average" is "when I keep the cheap answer, it is wrong at most 5% of the time". Averages cannot give that. A bound can.

**How.** Hold back some graded tasks that the model has not seen. Sort them by the model's guess that the probe is right. Take the top n, and count the wrong ones, k. If the true error rate among such tasks were above 5%, seeing so few wrong ones would be unlikely. The exact binomial bound (Clopper and Pearson) turns k and n into a statement: "with 95% confidence the true error rate is at most u". If u is at most 5%, that threshold is certified. Ten sizes were tried, each at 99.5%, so that choosing among ten still holds at 95%.

**What came out.** Almost nothing could be certified (`escalation: guarantee`). In coding a threshold passed in 3 of 60 splits, in multiple choice in 1 of 60. In the other splits the rule kept no answer, which means: escalate everything. Where it did keep answers, their error rate on the held-out tasks stayed below 5% every time.

**Why so little.** The bound needs room. Tested at 99.5%, a set of 100 kept answers cannot pass even when none of them is wrong. A set of 145 passes only with none wrong. A set of 600 passes with at most 16 wrong, which is 2.7% (worked out with `escalation.upper_bound`, and a unit test holds these three cases). The thresholds were chosen on 145 coding tasks and 600 multiple-choice tasks, and the probe is wrong on 10% and 14% of them. So in coding the model has to put at least 104 of 145 answers in a row without a single wrong one among them. More graded tasks or a looser target, say 10%, would certify more.

**What the bound guarantees.** If the future tasks come from the same source as the held-back ones, then with 95% confidence the kept answers are wrong at most 5% of the time.

**What it does not guarantee.**

1. Nothing about a single answer. It is a rate over many.
2. Nothing if the traffic changes. Other subjects, another prompt, or a new model version break the assumption.
3. Nothing about the 5% of cases where the procedure itself fails. 95% confidence means one certified threshold in twenty may be wrong.
4. Nothing about cost or about the average quality. A rule that keeps nothing is perfectly safe and saves nothing.

## 8. Why the signal is weaker than it looks

The probe's thinking length is a real sign of trouble. Sort the multiple-choice tasks by how long `haiku-med` thought, and cut them into tenths (`escalation: by_thinking`). In the first tenth the probe gets 94% right. In the last tenth it gets 65%. Opus falls much less, from 96% to 88%. So the gap that escalation could close grows from 2 points to 23.

But the hard tasks are dear for everyone. On that last tenth an Opus answer costs 2.8 times its own mean, and on the first tenth 0.44 times. What counts is points per dollar. Escalating to Opus buys roughly 900 to 1,900 points per dollar in the first three tenths and 1,800 to 2,600 in the last three. That is a factor of about two, where the gap in accuracy suggested a factor of ten.

This is also why the category router is hard to beat. It already sends the categories with the best return to the strong arm. The probe then has to find, inside a category, tasks whose return is clearly better than their neighbours'. Thinking length alone finds few. The example tests in coding find some.

The figure is `figures/live/escalation_why.png`. Its third column leaves out `haiku-high`, because it costs about what the probe costs, and a ratio with almost nothing below the line swings wildly. The table behind the figure holds it.

## 9. How much is there to win at all

An oracle that knows every arm's answer shows the ceiling, but only if it is scored on answers it has not seen. On the 700 tasks that every arm answered twice, an oracle built on the first answers gets 95.7% at the 25% budget on those answers, and 90.4% when the same choices are scored on the second answers. The best mix gets 87.2% there (`escalation: ceiling`). So about 3 points over the mix is what a perfect per-task router could hold on fresh answers at 25%, and under 1 point at 50%. The category router has 0.7 of those 3 points and the escalation router 1.1.

With seven arms the ceiling is about the same: 96.3% on the answers it was built on, 90.7% on second answers, and 87.2% for the best mix (`escalation_wide: ceiling`). Part A counts it on all 828 tasks with two answers and gets 3.2 points over the mix at 25%, from 1.3 to 5.2, and nothing at 50% (`effort: two_samples`).

Asking the probe twice is another cheap signal. Its two answers differ on 38 of 500 multiple-choice tasks. When they differ, the first one is right half the time, and Opus is right on 84% of those tasks. When they agree, the probe is right 88% of the time (`escalation: asked_twice`). It is a table and not a policy, because the second answer costs a second call and only 700 tasks have one.

## 10. What MLflow keeps

Part C tries several predictors, several shares of fitted tasks, and two menus. That is the situation where people lose track of which run gave which number. MLflow is a tool that keeps a record of runs.

For every run it stores three things: the **parameters** that went in (menu, predictor, share of fitted tasks, number of splits, seed), the **metrics** that came out (the gain at each budget, the interval of the primary, AUC and Brier score of the probe), and the **artifacts**, which are files that belong to the run (the results file and the figure). A local web page shows the runs side by side and lets you sort and compare them.

Here it runs with a local folder, `mlruns/`, and no server. The folder is not in git, because it holds run ids and times that change on every run. What is in git is a small table of the 20 runs, `results/live/escalation_runs.csv`. MLflow holds no number of its own: every metric is read from the results file that the report reads, and a test checks that the table and the results file agree.

One practical detail: MLflow 3.18 keeps its file store in maintenance mode and uses it only when `MLFLOW_ALLOW_FILE_STORE=true` is set. The code and the Makefile set it.

## 11. What was planned first, and what was not blind

- **Part A** was planned before any answer of the new arms existed.
- **Part B** on Gate 2B's five arms uses answers whose result was known. It cannot surprise, and it says so wherever it appears.
- **Part C** was planned before its code read an evaluation row, and its code was checked on made-up data first. On data where the signals are pure noise it claimed a gain in 0 of 20 datasets. On data where they carry something it found the gain in 85% and 100% of them (`escalation_check: worlds`). But the reviewer had already looked at some of the real data and found roughly "no gain". So the plan could not be written in ignorance of the answer. What the plan could still do is fix the one primary predictor, the controls, and the way of scoring, so that nothing could be chosen after the fact.

Two things changed after the plan was committed, both before part C scored anything, and both are in the plan's last section. One coding task shows no example test, so its answers are not run and get zeros for that signal. A refused answer has no count of thinking tokens, so its thinking signals are 0.

## 12. Questions you may be asked

**Does Opus need its highest effort?** On these tasks `xhigh` is 0.6 points better than `medium` and 0.8 better than `low`, and both gaps are measured. It costs 41% more than `medium`. One more right answer costs $0.28 through that step. The best mix buys one for $0.04 at a quarter of Opus's cost. So it is worth it only near the top of the budget range.

**Your number for part A is zero. Is that a failed experiment?** No. The plan named the number before the data: the best mix at 25%, with and without the new arms. At 25% the mix is made of Haiku and Sonnet, and Opus at any effort is not on that stretch of the line. The same number is +0.65 points at 50% and +1.15 at 75%.

**Why can that number not be negative?** The best mix is picked with hindsight from the menu, and a larger menu contains the smaller one. A router has no such floor, so the routers are reported beside it.

**Then what did the cheaper Opus arms change?** The router. With seven arms the category router gains 1.6 points over the best mix at 25%, where it gained 0.7 with five. It sends law and psychology to Opus at low effort and keeps math and coding on Haiku.

**What is a shadow price?** The price of the budget. It says how many more right answers one more dollar buys at the margin of the best plan. Turned around, it is what one more right answer costs there. A step in effort is worth taking only if it buys a right answer for less.

**What does "within one point" mean, and did you show it?** I fixed a margin of one point before the data. To show that a cheaper arm is within it, the whole interval of the difference must lie above -1.0. For `opus-med` the interval runs from -1.004 to -0.18, so it misses by a hair. I report that as not shown.

**What is the router worth in dollars?** At the quality it reaches for a quarter of Opus's cost, it is 19% cheaper than the best mix of single models, with an interval from 6% to 33%. It is the same result as the 0.7 points of Gate 2B, read sideways. With Opus at lower effort on the menu it is 36% cheaper, from 25% to 45%.

**Why is a 0.7-point gain a 19% saving?** Because the line of the mix is flat. To buy 0.7 points the mix has to move traffic to a model that costs many times more. A small step up in quality is a long step to the right in cost.

**Why did you not lead with the 19%?** It was computed after the gain was known, from the same curves. It is a translation and no new evidence. And its interval is wider.

**What is escalation, and does it work here?** Ask the cheap model first, look at its answer, and pay a stronger model only when the answer looks doubtful. Here it gains 0.4 points over a router that only knows the category, at a quarter of Opus's cost, and nothing measurable at half. In coding it gains 1.6 points. With seven arms to escalate to, the numbers are the same.

**Why does it work in coding and hardly in multiple choice?** Coding tasks show example tests, and running them on the cheap answer is a strong and free check. A multiple-choice letter has no such check. Only the thinking length is left, and the hard questions are dear for the strong model too.

**How do you know the gain is not an artefact?** Three controls. Paying the probe without using it loses 0.24 points. Shuffling the signals between tasks loses 0.33. Random escalation loses 1.2. And the code found no gain on made-up data that had none.

**What is AUC, and what was yours?** The chance that a right answer gets a higher guess than a wrong one. 0.92 in coding and 0.76 in multiple choice, against 0.74 and 0.62 from the category alone.

**What is the Brier score?** The mean squared distance between the guessed chance and what happened. It also punishes guesses that are in the right order but too high or too low.

**What is calibration?** Of the answers that got a guess of about 90%, about 90% should be right. A reliability table checks that bin by bin. Mine is close in multiple choice.

**Can you promise an error rate?** Only with a bound and held-back data. I tried to certify "at most 5% wrong among the kept answers, with 95% confidence". With 145 and 600 tasks to choose the threshold on, almost nothing passed. Where something passed, it held.

**What does such a bound not give you?** Nothing for a single answer, nothing once the traffic changes, and nothing about cost.

**What would you do with more budget?** Buy second answers for all tasks. Then the oracle could be scored honestly on all of them, and asking the probe twice could be tested as a policy and not only as a table.

**What does MLflow do for you?** It keeps each run's settings, results, and files, and shows the runs side by side. The numbers in the report still come from results files in git, and a test checks that both agree.

## 13. Run it yourself

```bash
make test
```

```bash
make gate-2c
```

```bash
make mlflow
```

The first checks the code and that every page follows from the results files. The second rebuilds Gate 2C's results, figures, and numbers page from the small tables in git. It takes about 45 minutes and sends nothing. The third writes the runs of part C into `mlruns/` and serves MLflow's page on `http://127.0.0.1:5000`.
