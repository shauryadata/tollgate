-- Question: On which day, and under which prompt, did the models refuse to answer?
-- Read it: A row is a day, a family and a prompt. Look at December 23 under the bank's prompt for MMLU-Pro, and
-- at the days after it, when the answer-only prompt was in use.
with per_day as (
    select
        sent_on,
        family,
        prompt,
        sum(answers) as answers,
        sum(refusals) as refusals,
        sum(refusals_after_thinking) as refusals_after_thinking
    from {{ ref('mart_refusals') }}
    group by sent_on, family, prompt
)

select
    sent_on,
    family,
    prompt,
    answers,
    refusals,
    round(100 * {{ ratio('refusals', 'answers') }}, 2) as refused_percent,
    refusals_after_thinking,
    sum(refusals) over (partition by family order by sent_on, prompt) as refusals_so_far_in_the_family,
    round(
        100 * {{ ratio('refusals', 'sum(refusals) over (partition by family)') }},
        1
    ) as percent_of_the_family_refusals
from per_day
order by family, sent_on, prompt
