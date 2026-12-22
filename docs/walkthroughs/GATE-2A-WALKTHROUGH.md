# Gate 2A walkthrough

This is for you, Shaurya. It explains what Gate 2A built and why, in plain words, and ends with questions an interviewer is likely to ask, with short answers. Every result comes from a file in `results/live/`. The source is given as `file: key`, and the same numbers appear in `docs/live/NUMBERS.md`.

## 1. What this gate did

Gate 1 routed queries between models that other people had measured. The question now is whether routing gains more with current Claude models, measured first-hand. That needs three things before any large run: a way to send thousands of paid requests without losing or repeating one, graders that can be trusted, and a price for the full run. Gate 2A built those three and tried them on calibration tasks. It makes no claim about routing gains. That is Part B.

The tasks and prompts are the response bank's own. So every Claude answer joins, task by task, to the bank's five models.

## 2. The arms

An arm is a model at one effort level. These are the six arms, with your correction to the two Opus levels.

| Arm | Model | Thinking | Effort |
|---|---|---|---|
| `haiku-off` | Claude Haiku 5.5 | off | `medium` |
| `haiku-med` | Claude Haiku 5.5 | adaptive | `medium` |
| `sonnet-low` | Claude Sonnet 5.6 | adaptive | `low` |
| `sonnet-med` | Claude Sonnet 5.6 | adaptive | `medium` |
| `opus-med` | Claude Opus 5.6 | adaptive | `medium` |
| `opus-xhigh` | Claude Opus 5.6 | adaptive | `xhigh` |

**Why is effort part of the arm?** Because the router can choose it, and it changes everything the router cares about. The same model at another effort level has another quality, another cost, and another speed on the same task. In the linear program an arm is a column `j` with its own `q_ij` and `c_ij`. The program does not know or care that two columns share the same weights.

Adding a column can never lower the true optimum, because the old plan is still allowed and simply gives the new arm no traffic. With predicted values there is a price for it: more columns give the optimizer more chances to pick one whose quality was overestimated. That is the optimizer's curse from Gate 1.

Effort is a hint and not a token budget. The model still decides on each task whether to think, and for how long. In the smoke test Opus at `xhigh` thought in one of its three answers (`api_check: smoke`). That is by design. The documentation says that no level guarantees thinking. So the cost of an arm has to be measured. It cannot be worked out from the settings.

**What if an answer is cut off?** Thinking counts toward `max_tokens`, the most an answer may write. An answer that reaches the limit scores 0, even if it was on its way to the right result. An arm that is cut off often would look worse than it is. You did not want that, so there is a rule: Opus at `xhigh` first answers 20 tasks of each family, and if 2 or more of the 20 are cut off, a lower level takes its place.

The rule was committed before any Claude answer existed. That order matters. Someone who picks the threshold after seeing the answers can always find one that gives the result they hoped for, without meaning to.

## 3. The Batch API, and why it fits evaluation

A batch is one call that hands over up to 100,000 ordinary requests. The API works through them in the background. Most batches finish within an hour, and after 24 hours whatever is left expires unbilled. The results come back as one file, in any order, so each request carries a `custom_id` to match it with its answer. Every token costs half the standard price.

Evaluation suits it well. Nobody is waiting for an answer, the requests do not depend on each other, and half the price buys twice the tasks. It does not suit a product with a user on the other side. It also cannot measure speed, because the time in the queue says nothing about the model. So the latency probe sent its requests one at a time, streaming, at full price.

One habit follows from how batches work. The API checks the contents of a batch only when the batch ends, so one wrong field could waste an hour. The harness therefore tests every arm with single requests first, and sends the first chunk of each run alone.

## 4. The spend guard

**The ledger.** `data/live/ledger.jsonl` gets one line per event, and lines are only ever added. Before anything is sent, an *estimate* line is written and forced to disk. Then comes the call, then a *submitted* line with the batch id, then the raw results, then an *actual* line with the cost worked out from the token counts the API returned.

**The cap.** A chunk is sent only if both sums stay within the cap:

1. spent so far + projected cost in flight + projected cost of the next chunk
2. spent so far + worst case in flight + worst case of the next chunk, where the worst case is every answer running to `max_tokens`

The first is the gate's rule. A projection can be too low, so the second asks the same question of the worst case. With both, nothing that has been sent can cross the cap, however the answers turn out. When only the worst case fails, a smaller part goes first, and its real cost then makes room for the rest.

**Measured before paid.** Both sums are only as good as the token counts in them. So a free preflight counts the tokens of a few prompts of every kind, for every arm that gets them, and nothing goes out that it has not covered. The judge check in section 11 first slipped past this rule. Its sums rested on a guess and were too low, so it cost $0.0243 instead of the projected $0.0167 (`pilot: spend/runs`). The gap is closed, and a test covers it.

**The crash window.** The dangerous moment is after the API has accepted a batch and before its id is on disk. Crash there, and the money is committed while the program does not know it. The API has no idempotency key, which is a label that would make a repeated call harmless, and a batch has no name field. So the estimate line is the trace. On the next start, an estimate without a batch id makes the harness list the batches in the workspace and look for one that it does not know, made since the estimate, with the same number of requests. One match is adopted. No match means it was never created, and the estimate is closed at zero. Two matches stop the run and ask you. The workspace belongs to this project alone, which is what makes that search safe.

A single request leaves no list to search. If one is interrupted, the ledger books the most it could have cost and sends it again. That can overstate the spend, and never understate it.

The tests stop the harness at every step of this sequence, start it again, and check that each request was answered and paid for exactly once.

**Why not rely on the limit in the Console?** It is a good second guard, and the owner setup asks for one. But the documentation says batches may go slightly over it. It is also monthly, so it knows nothing about a gate's own cap.

## 5. Two costs that never mix

**Billed cost** is what was paid. The cap uses it. **List cost** is token counts times the standard price. The optimizer uses it as `c_ij`.

The optimizer has to know what it costs to serve a query with a model. The batch discount is a fact about how I collected the data, not about the model. A live router serves one query at a time at the standard price. If `c_ij` were the billed cost, an arm would look half as expensive when its answers came from a batch as when they came from the latency probe, and every comparison with another provider's model would be off by a factor of two.

A constant factor on every cost would not change which plan is best at a budget given as a share of a reference model's cost. But it would double the shadow price, since that is quality per dollar, and it would make every dollar figure wrong.

## 6. How a grader is validated

A grader is a measuring instrument, so it is checked against known values before use. The bank publishes both the answers of its five models and their scores. So my graders scored the bank's answers, and the two sets of scores were compared one by one. The targets were set before looking: at least 99.5% for multiple choice and 98% for code.

**Multiple choice: 99.918% of 20,640 answers agree** (`grader_parity: mmlu_pro/agreement`, `mmlu_pro/cells`). The 17 that differ all score 1 here and 0 in the bank. In 16 the model wrote "the correct answer is (B)" where the bank wants "the answer is (B)". One gave the correct letter, kept writing, and was cut off. The bank gives a cut-off answer 0.

**Code: 99.69% of 1,940 answers agree** (`grader_parity: livecodebench/agreement`), and all 440 on the calibration tasks (`per_split/cal`). The 6 that differ passed here and failed in the bank. My guess was that the bank's machine was slower, so that programs near the 6-second limit failed there. A guess like that can be tested: I ran the slow answers again with half the time per test. All 6 then failed here too. Of the 1,654 answers that stay under 3 seconds on every test, the bank failed none (`slow_answers`).

Three rules make this honest. The target comes first. Every disagreement is read and explained, not only counted. And nothing is tuned to raise the agreement, because that would hide the difference without removing it. The graders were then frozen in a commit before any Claude answer was graded.

## 7. The container for model-written code

A coding answer is graded by running it. That is code nobody has read. It is very unlikely to be hostile, but it can loop forever, eat all memory, or delete files by mistake. The grading code from LiveCodeBench is also someone else's. So both run only inside a container: a process with its own view of the file system, network, and other processes, and with limits the kernel enforces.

| Flag | What it does |
|---|---|
| `--network none` | There is no network. Code cannot send anything out or fetch anything. |
| `--read-only` | The container's own files cannot be changed. |
| `--tmpfs /tmp:...,noexec,size=128m` | One scratch folder in memory, 128 MB at most, gone afterwards. Programs put there cannot be started. |
| `--mount ...target=/job,readonly` | The only shared folder. It holds one task's tests and answers. The repo and the home folder are never shared. |
| `--mount .../output.json` | The one file on the Mac that the container may write. |
| `--ulimit fsize=67108864` | No file may grow past 64 MB, which also limits that one output file. |
| `--memory 4g --memory-swap 4g` | 4 GB of memory. The two numbers are equal, so there is no swap on top. Beyond that the kernel stops the code, not the Mac. |
| `--cpus 6` | At most six processor cores. |
| `--pids-limit 128` | At most 128 processes, so code that keeps copying itself runs into a wall. |
| `--cap-drop ALL` | Removes the special powers that root normally has, such as changing owners or mounting disks. |
| `--security-opt no-new-privileges` | No program can gain rights that its parent did not have. |
| `--user 10001:10001` | Runs as a user with no rights, not as root. |
| `--ulimit core=0`, `--log-driver none` | No crash dumps and no logs, so endless printing cannot fill the disk. |
| `--pull never` | Uses only the image built here and never downloads another one. |
| `--rm`, `--init`, `--name` | Deletes the container afterwards, cleans up dead processes inside it, and gives it a name so that a stuck one can be stopped. |

A list of flags is a claim, so `experiments/live/sandbox_check.py` attacks the container and records what happens. It tries a loop that never ends, a memory hog, a fork bomb, a program that kills every process, a call to the internet, a look at the Mac's files, and endless printing. Every attack fails, and honest answers graded beside them still pass (`sandbox_check: checks`).

Writing this table is what found two real gaps. The job folder could be written, so code could have filled the Mac's disk with many 64 MB files. Code could also write an output file that said it had passed, and then stop the grader. Both were first shown to work, then closed, and both are now part of the check. The output counts only if the grader itself comes to a normal end.

One limit remains, and it is worth saying aloud. The container protects the Mac. It does not make the score proof against an answer written to cheat this exact grader, because the tests have to be in memory next to the code that they test.

## 8. Why a pickle inside a dataset field is dangerous

A pickle looks like data and is a small program. Loading it runs its instructions, and one of them can import any function and call it. So `pickle.loads` on a file from the internet lets whoever wrote the file run commands as you.

LiveCodeBench keeps its private tests as text inside an ordinary JSON file. Decode the text, unzip it, and there is a pickle. JSON is safe to load, so nothing warns you, and the benchmark's own loader calls `pickle.loads` on it. Anyone who could change that one field could run code on every machine that uses the benchmark.

What the pickle holds is a single string. A string needs no imports. So the decoder in `src/tollgate/live/testcases.py` allows none, not even harmless ones. A test builds a pickle that calls `os.system`, shows that an ordinary load really runs it, and checks that this decoder refuses it.

## 9. Run-to-run noise, and what it does to an oracle

Ask the same model the same question twice and the answers can differ. The second pass over the multiple-choice tasks measured how often.

| Arm | Moved between right and wrong | Chose another letter |
|---|---|---|
| `haiku-off` | 4.7% | 7.8% |
| `haiku-med` | 3.1% | 4.7% |
| `sonnet-low` | 3.1% | 3.9% |
| `sonnet-med` | 0% | 0.8% |
| `opus-xhigh` | 0% | 0% |

These are shares of 128 questions (`pilot: noise`). Zero does not mean never. With 128 questions, a true rate of up to 2.9% can still show up as zero. The letters move a little more often than the scores, because an arm can go from one wrong letter to another.

This matters for the "oracle", the plan that knows which arm answers each task correctly. With one sample per task and arm, the oracle does not pick the arm that is best at the task. It picks an arm that happened to be right this time.

Take a task on which each of two arms is right half the time. No router can score more than 50% on it. But the chance that at least one of two single samples is right is 75%, so the oracle reports 75%. The extra 25 points are luck, and no predictor can ever reach them. With five such arms it would report 97%. On tasks where every arm is certain to be right or certain to be wrong, nothing is added. So the size of the error depends on how many tasks are close to a coin flip, and that is what a repeat run measures. If two runs of an arm disagree on a share `f` of the tasks, then the average of `p(1 - p)` is `f / 2`. For `haiku-off` that is 2.3%, as if about 9% of the questions were pure coin flips and the rest were certain. So the effect is small here but not zero, and it is largest for the cheapest arm, which is the one a router wants to use most.

The remedy is to choose with one sample and score with another. The luck of the first sample does not carry over to the second. Part B repeats a tenth of its tasks for this reason, and this gate reports no oracle at all.

## 10. What the pilot says

The pilot and its smoke test took 1,948 requests and $7.46 (`pilot: spend/runs`, all but the judge's). Its tasks are for calibration, so it says what each arm costs and how it behaves. It does not say whether routing helps.

| Arm | MMLU-Pro, 128 tasks | Cost per task | Coding, 88 tasks | Cost per task |
|---|---|---|---|---|
| `haiku-off` | 85.2% | $0.000326 | 79.5% | $0.000388 |
| `haiku-med` | 89.1% | $0.000449 | 87.5% | $0.00128 |
| `sonnet-low` | 93.0% | $0.00795 | 94.3% | $0.00711 |
| `sonnet-med` | 93.8% | $0.00848 | 93.2% | $0.00763 |
| `opus-xhigh` | 96.1% | $0.0174 | 94.3% | $0.0203 |

Costs are list prices (`pilot: results`). The 95% intervals are 7 to 17 points wide, so do not rank the top three by this table.

**The jump is between Haiku and the rest.** Sonnet costs about 18 times as much as `haiku-med` per MMLU-Pro task and gets 5 more tasks right out of 128. That gap in price and that small gap in quality are the reason to try routing. Whether a router can find those few tasks in advance is the question for Part B.

**Thinking helps Haiku the most.** On coding it raised the score from 70 to 77 of 88. It also has a long tail: 3 answers spent all 20,000 tokens on thinking and never wrote a program.

**Effort is a hint, and the pilot shows it.** On the same 60 tasks, Opus at `medium` never thought. At `xhigh` it thought on 19 (`pilot: same_tasks_as_extra_arm`). It got all 60 right both times.

**The benchmark has mistakes of its own.** Four of the 88 coding tasks were passed by no model at all, not even one of the bank's. One has a broken test. The other three accept several answers, but the grader knows only one, so it refused 24 answers that were valid. Two of the five multiple-choice tasks that Opus missed have a wrong key, which a formula shows (`disputed_tasks`). So a score near 95% can already be close to the ceiling.

**A lesson from that check.** Opus and both Sonnet arms had chosen the same "wrong" letter on all five tasks. That looked like proof that the keys were wrong. Then I counted how often several arms agree on a letter against the key: on 8 of 128 tasks, and on 3 of those Opus sided with the key. Models share mistakes, so agreement is a hint. The formula is the proof.

## 11. Can a model do the grading?

Many tasks have no fixed answer to compare with. Then a second model is often asked to grade, an "LLM judge". A judge makes mistakes too, so it has to be tested first on cases where the right verdict is known. This small experiment is practice in that.

`haiku-off` read 600 finished MMLU-Pro answers. For each one it got the answer and the reference letter. It had to say which letter the answer ends on, and whether the two are the same. It did not see the question, so that it would compare letters and not start solving. Its reply is JSON in a fixed form that the API enforces, which is called structured outputs. The deterministic grader's scores are the truth here.

| What the grader found | Judge: it matches | Judge: it does not |
|---|---|---|
| the right letter | 490 | 1 |
| a wrong letter | 0 | 107 |
| no letter | 0 | 2 |

This is a confusion table (`judge_check: confusion`). The judge agrees with the grader on 599 of 600.

**Why agreement alone is not enough.** In the pilot 92% of the multiple-choice answers are right (`judge_check: pool`). A lazy judge that says "it matches" every time, without reading, would agree with the grader on 92% of them. Cohen's kappa corrects for this. It compares the agreement with what the totals alone would give. The lazy judge gets 0, a perfect one gets 1, and this one gets 0.994.

**Test both kinds of mistake.** A judge can turn down a right answer or let a wrong one pass. A plain random sample would hold only about 46 wrong answers, too few to test the second kind. So the judge got all 109 answers that the grader had scored 0, and the rest was drawn at random from the right ones. It let none of the 109 pass. Its one mistake was of the first kind: an answer ends on the letter I, and the judge reported no letter.

**What this shows, and what it does not.** A cheap model can do this job. But the job is easy, because nearly every answer ends on a stated letter, and here a fixed rule does it for free. The method is what carries over: known labels, both kinds of mistake, kappa next to agreement, and reading every disagreement.

## 12. What Part B would cost

The plan takes the pilot's mean cost per task for each arm, adds 25% for safety, and adds a repeat run on 10% of the tasks and a new latency probe. 24 combinations are priced in `plan: plans`. 8 of them fit $60, 17 fit $100, and all fit $150.

**The recommendation is 2,000 MMLU-Pro tasks, 300 coding tasks, and the five arms without `opus-med`, for a projected $55.83** (`plan: recommended`). The next larger size goes past the $60 a month.

**How many tasks are enough?** That depends on how small a difference you want to see. All arms answer the same tasks, so only the tasks on which two arms disagree carry information. In the pilot the two most different arms disagreed on 12.5% of the MMLU-Pro tasks. With 2,000 tasks, the difference between them is then known to about 1.5 points either way. With 4,000 it is 1.0 (`plan: precision`). Twice the money buys only 1.4 times the precision, because the error shrinks with the square root of the number of tasks.

**It can grow.** The tasks have a fixed order and Part B takes the first ones. Going from 2,000 to 4,000 later costs only the new tasks.

## 13. The two figures

Each PNG in `figures/live/` has a CSV beside it with the numbers it draws.

| Figure | What it shows |
|---|---|
| `quality_cost` | Quality against list cost per task for every arm, in both families, with 95% intervals and the bank's five models on the same axes. |
| `token_breakdown` | Where each arm's tokens go: the prompt, the visible answer, and thinking. |

## 14. Likely questions and short answers

**What is an arm?** A model at one effort level. The router chooses both at once, because both change quality and cost.

**Why the Batch API?** Nobody waits for an evaluation, the requests are independent, and every token is half price. Speed was measured separately with single streaming requests.

**How do you make sure you never overspend?** Every chunk is written to a ledger with its projected and worst-case cost before it is sent. It goes out only if spent plus in flight plus next stays under the cap for both numbers. Paid commands are dry runs unless `--execute` is given.

**Why write the rule for cut-off answers before the run?** So that the results could not influence it. The commit dates prove the order.

**What if the program crashes right after submitting?** The estimate line without a batch id marks that moment. The next start searches the workspace for the unknown batch and adopts it instead of sending it again.

**Why does the optimizer get list prices when you paid half?** The discount belongs to how the data was collected. A live router pays the standard price for each query.

**How do you know your graders are right?** They scored answers whose scores were already known, against targets set in advance, and every disagreement was explained. 99.92% of the multiple-choice scores and 99.69% of the coding scores agree.

**Why not adjust the grader until it agrees completely?** That would hide a real difference. The point is to know its size and its cause.

**Would you let a model grade the answers?** Only where no fixed rule works, and only after testing it on cases with known verdicts. Where a rule works, it is free and gives the same result every time. My judge agreed with the rule on 599 of 600 answers, and the one difference was the judge's mistake.

**Your judge agrees 99.8% of the time. Why report kappa as well?** Because most answers are right, a judge that always says yes would also agree most of the time. Kappa gives that judge a 0.

**Is a container enough for untrusted code?** For this purpose, yes, with these flags and after attacking it. A container shares the kernel of its host. On a Mac that host is Docker's own small virtual machine, which adds a second wall. For code from real attackers I would use a virtual machine per job.

**What is wrong with `pickle.loads` on a dataset?** Loading a pickle can run any command. The field needs only a string, so the decoder allows no imports.

**What if the benchmark is wrong?** Some of it is. I looked at the tasks that every model failed and at the ones that the best arm missed, and checked them by calculation or by the task's own rules. The scores stay as they are, so that they can be compared with the bank's. The number of broken tasks is reported next to them.

**Why not simply drop the tasks that look wrong?** Because they were found by looking at the answers. Dropping tasks that my models failed would raise my scores. A fair list has to come from a rule that does not see any score, and it has to be fixed before the next run.

**Two arms agree with each other and not with the key. Is the key wrong?** Not necessarily. Models share mistakes. It is a reason to look, not a result.

**Can you say that routing helps with Claude models?** Not yet. The calibration tasks are too few to support it, and one sample per task would flatter the answer. Part B is designed to settle it.

**Is the comparison with the bank's models fair?** Only roughly. They ran in September 2026 at high reasoning effort, and their cost is a provider's bill with cache discounts. Mine is the list price from token counts in December 2026, with no caching. The tasks, prompts, and grading rules are the same.

## 15. Run it yourself

```
make test         # lint and every test
make live-status  # key, Docker, spend, and progress. Sends nothing.
make live-report  # rebuild the results, figures, and docs/live/NUMBERS.md from the tables in git
```
