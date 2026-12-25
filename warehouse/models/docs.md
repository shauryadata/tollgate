{% docs task_id %}
The task's name: its family, a colon, and its id in the benchmark, for example `mmlu_pro:3860`.
{% enddocs %}

{% docs arm %}
An arm is one model at one effort setting, for example `sonnet-low`. A request is sent to an arm.
{% enddocs %}

{% docs run %}
The run that sent the request. A run is one planned piece of work of a gate, for example `c1`, the main run of Gate 2B.
{% enddocs %}

{% docs sample_index %}
0 for the first answer of an arm to a task. 1 for the second, which exists for some tasks and measures run-to-run noise.
{% enddocs %}

{% docs family %}
The benchmark the task comes from: `mmlu_pro` (multiple choice) or `livecodebench` (coding).
{% enddocs %}

{% docs category %}
The family, a colon, and the task's subject (MMLU-Pro) or difficulty (LiveCodeBench). The category router sees only this.
{% enddocs %}

{% docs split %}
`cal` for a calibration task, `eval` for an evaluation task. The split belongs to the task and comes from the task list.
{% enddocs %}

{% docs prompt %}
The wording the task was sent with: `bank`, the bank's own prompt, or `answer_only`, which asks for the letter alone.
MMLU-Pro counts with `answer_only` and LiveCodeBench with `bank`.
{% enddocs %}

{% docs gate %}
The gate that paid for it: `2A` the pilot, `2B` the evaluation, `2C` Opus at lower effort.
{% enddocs %}

{% docs mode %}
How the request was sent: `batch` (billed at half the list price), `sync`, or `stream`.
{% enddocs %}

{% docs model %}
The model behind the arm, for example `claude-sonnet-5-6`.
{% enddocs %}

{% docs quality %}
1 if the answer is right and 0 if it is not. A refusal and a cut-off answer score 0.
{% enddocs %}

{% docs outcome %}
What became of the answer: `correct`, `wrong`, `refused`, `truncated` (cut off by the token limit), `unparsed` (no
answer could be read), `runtime_error`, or `time_limit`.
{% enddocs %}

{% docs status %}
`succeeded` if the API returned an answer. Every answer in the committed files has it.
{% enddocs %}

{% docs stop_reason %}
Why the model stopped, as the API reports it: `end_turn`, `refusal`, or `max_tokens`.
{% enddocs %}

{% docs attempts %}
The requests it took to get this answer. More than 1 if a request failed and was sent again.
{% enddocs %}

{% docs input_tokens %}
Tokens of the prompt, as the API counts them.
{% enddocs %}

{% docs output_tokens %}
Tokens of the answer, as the API counts them. Thinking tokens are inside this number.
{% enddocs %}

{% docs thinking_tokens %}
Tokens the model spent thinking before it answered. Empty when the API reports no count, as for a refusal.
{% enddocs %}

{% docs list_cost_usd %}
What the answer costs at list price, in dollars: tokens times the prices of the model. Routing and every budget use
the list price.
{% enddocs %}

{% docs billed_cost_usd %}
What the answer was billed, in dollars. Half the list price for a batch.
{% enddocs %}

{% docs sent_at %}
When the request was sent, UTC.
{% enddocs %}

{% docs menu %}
A set of arms that a router may choose from. `claude5` is the five arms of Gate 2B. `wide` adds Opus at low and at
medium effort and has seven.
{% enddocs %}

{% docs workload %}
The tasks a number is about: `mmlu_pro`, `livecodebench`, or `pooled`, where each family weighs what it weighs in the
bank (11,904 and 967 tasks).
{% enddocs %}

{% docs budget_share %}
A budget as a share of the mean list cost of the reference arm, `opus-xhigh`. 0.25 means a quarter of what sending
everything to `opus-xhigh` costs.
{% enddocs %}

{% docs model_id %}
A model of the bank, for example `deepseek-v4-pro`. The bank is the public store of answers that Gate 1 used.
{% enddocs %}

{% docs loaded_at %}
When the loader first brought the row into the warehouse, UTC.
{% enddocs %}
