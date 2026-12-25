-- P11, third part. The spend fact adds up to the same bill per gate. These are the three ledger totals.
select
    gate,
    {{ whole_sum('requests') }} as requests,
    sum(billed_usd) as billed_usd
from {{ ref('fct_spend') }}
group by gate
