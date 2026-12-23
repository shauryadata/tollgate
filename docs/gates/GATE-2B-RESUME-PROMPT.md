# Gate 2B, resumed after the refusals of Dec 23

You are working for Shauryaditya Singh on the Tollgate project. This file continues `GATE-2B-PROMPT.md`. Where the two differ, this file wins. Everything it does not mention stays as that prompt and `docs/live/ANALYSIS-PLAN-2B.md` say.

If this is a new session, first read `BRIEF.md` (updated Dec 23), `GATE-2B-PROMPT.md`, the analysis plan, and `results/live/refusal_check.json`, and search the knowledge graph for `Tollgate`.

## What was reviewed

Your stop was right, and so was the diagnosis. An independent check from the files in git and the tables on disk found:

- Commit `ad4535f`, pushed, 74 commits, all by Shaurya, no key in history, EE 608 files untouched. 447 tests pass on a second machine, and the 16 skipped ones wait for data, results, or the tag.
- Gate 2B ledger: 28 estimates, 28 charges, 25 batches, none open, $8.1116, 4,049 requests. The largest "spent + worst case" was $69.98 of the $70 cap.
- 771 refusals in block 1, all `reasoning_extraction`. $1.98 was billed for refused requests. The multiple-choice part of block 1 cost $4.09 and cannot be used.
- One detail to add to the record. `haiku-off` had 1 refusal in the 250 MMLU-Pro requests sent at 16:30 UTC, and 34 in the 125 sent at 16:33 UTC with the rest of the block. Same arm, same kind of task, three minutes apart.

## Shaurya's decision

Option 1, with changes. It was decided from refusal counts and costs alone. The review looked at no quality number of block 1. Do not look at one before the amended plan is committed, and if you already saw one, say so in the report.

The reason is not only practical. The safeguard exists to stop people from collecting a model's reasoning. A benchmark prompt that asks for step-by-step answers, sent thousands of times, is that kind of traffic, whatever it is for. This project only needs the final answer. So it stops asking for anything else.

## Rules from now on

They are also in the brief, under "Requests to a model".

1. The bank's MMLU-Pro prompt is never sent again. No refused request is retried.
2. No request asks for reasoning, steps, or an explanation. Thinking stays in thinking blocks. Never ask for summarized thinking, and never store a thinking block.
3. One rewording, the one below. Do not try other wordings to see what passes. If the new prompt is refused, stop and report.
4. Shaurya is the only one who contacts Anthropic. He is sending his own message. Do not send anything, and leave `data/live/SUPPORT-MESSAGE.md` out of git.

## The changes

**1. The MMLU-Pro prompt.** One user message, built from the bank's task text:

```
The following is a multiple choice question about {category}.

{the question and its options, exactly as they stand in the bank's prompt, without the final "Answer:" line}

Reply with one line and nothing else: the answer is (X), where X is the letter of the correct option.
```

No worked examples. The frozen grader already reads this answer. Do not change the grader. Commit the template and a file of the hash of every built prompt before the first request. The prompts themselves stay out of git. Record which prompt a request used (`bank` or `answer_only`) in the tables and the schema page.

**2. The coding prompt stays as it is.** It never asked for reasoning. The five thinking arms were refused once in 1,210 coding requests.

**3. The arms.** `haiku-off` leaves the menu. With thinking disabled it writes its reasoning into the answer, and it was refused on 9% of the multiple-choice and 5% of the coding requests. Send it nothing more. Its answers stay as a record. `haiku-low` joins: `claude-haiku-5-5`, adaptive thinking, effort `low`. Check with the models endpoint that the API accepts it.

The menu `claude6` is now `haiku-low`, `haiku-med`, `haiku-high`, `sonnet-low`, `sonnet-med`, `opus-xhigh`. `claude3` is unchanged.

**4. What is lost.** The bank's models answered the old prompt. So `all11` is reported for `livecodebench` only. `bank5` is unchanged, since it uses only the bank's own answers. Say this plainly in the report.

**5. The cap.** $70 for the whole gate, including the $8.11 already spent. Shaurya's go-ahead for that cap stands. The stop rule on cost alone still applies.

## Steps

**Step A. Amend the plan first.** Add a dated section "Amendment of Dec 23" to `docs/live/ANALYSIS-PLAN-2B.md` with the changes above, the two rules of Step C, and the two side tables of Step F. State that it was decided from refusal counts and costs, before any quality number of block 1 was seen. Commit and push it before any request. Run `make test` before every commit.

**Step B. A small probe, about 70 single requests, a few cents.**
- New prompt: 10 calibration questions on each of the six arms. Take one question from each of biology, economics, law, math, health, chemistry, philosophy, computer science, psychology, and physics.
- `haiku-low` on 10 coding calibration tasks, at least 5 of them hard.
- It passes if no request is refused and the grader reads a letter in at least 9 of 10 answers per arm. If it does not pass, stop and report. Do not adjust the prompt.

**Step C. Calibration again.** As batches: the 128 MMLU-Pro calibration tasks with the new prompt on six arms, twice (samples 0 and 1), and the 88 coding calibration tasks on `haiku-low`. The first chunk of each arm and family holds at most 50 requests and goes alone. Then grade, and check:
- Refusals. If `haiku-low` is refused on more than 2% of its coding answers, drop it everywhere and go on with five arms. For any other arm over 2% in a family, stop and report.
- Format. If the grader finds no letter in more than 2% of an arm's complete answers, stop and ask. The grader stays frozen.
- Cost. Project the rest of the gate from these answers and apply the stop rule on cost.

**Step D. Ask once.** Tell Shaurya how many of the calibration requests were refused, how many requests are left, and what they should cost. Then ask: "Continue with the main run?" Go on only after a clear yes.

**Step E. The main run.** At the end every arm of the menu must have:

| Data | Tasks |
|---|---|
| MMLU-Pro, new prompt, sample 0 | Evaluation tasks 1 to 1,500 |
| Coding, sample 0 | Evaluation tasks 1 to 967. Block 1 exists for five arms. `haiku-low` needs all four blocks |
| Second sample (`b2`) | The first 200 MMLU-Pro and the first 100 coding evaluation tasks |
| Token-limit side check (`b4`) | As planned |

Keep the four blocks. In every block, each arm and family first sends a chunk of at most 50 requests. The rest of that arm's block goes only if at most 1 of them was refused. If any chunk comes back with more than 2% refused, collect what is paid for, send nothing more, and report. Name the runs as you see fit, as long as old-prompt answers can never be mixed with new ones.

**Step F. Analysis, as planned, with these additions.**
- A side table on the 128 calibration questions for the five arms that answered both prompts: quality with a paired interval, list cost, and thinking tokens under each prompt. It shows what moving the reasoning out of the answer changed.
- A side table for `haiku-off`: what it scored and how often it was refused. It is in no menu.
- A section on the refusals in the report: the timeline, the counts by arm and by subject, the batch that changed within three minutes, what was billed, and what the change of prompt costs in comparability.

**Step G. Finish** as Step 9 of `GATE-2B-PROMPT.md` says. The walkthrough gets one more question to prepare Shaurya for: what happened on Dec 23, why the prompt was changed and not worked around, and what that did to the comparison with the bank.

## Stop and report at once if

- the probe or any chunk is refused beyond the rules above,
- a price, a model id, or the Batch API's behaviour differs from the config,
- the projection of the rest goes over the cap and the stop rule cannot fix it,
- Shaurya relays an answer from Anthropic that changes any of this.
