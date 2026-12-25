-- Question: What did each gate spend by day, and what had it spent up to that day?
-- Read it: A row is a gate and a day. The last column is a window function: for each row it adds up the rows
-- of the same gate up to that day, and the rows stay apart.
with per_day as (
    select
        gate,
        sent_on,
        sum(billed_usd) as billed_usd
    from {{ ref('fct_spend') }}
    group by gate, sent_on
)

select
    gate,
    sent_on,
    round(billed_usd, 2) as billed_usd,
    round(sum(billed_usd) over (partition by gate order by sent_on), 2) as billed_so_far_usd
from per_day
order by gate, sent_on
