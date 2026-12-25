-- One run, with its gate's cap and what share of the list price its way of sending is billed at.
select
    runs.run,
    runs.gate,
    runs.purpose,
    runs.mode,
    modes.billed_share_of_list,
    runs.sample_index,
    runs.split,
    runs.counts as is_counted,
    runs.position as run_order,
    caps.cap_usd
from {{ ref('seed_runs') }} as runs
inner join {{ ref('seed_modes') }} as modes
    on runs.mode = modes.mode
inner join {{ ref('seed_caps') }} as caps
    on runs.gate = caps.gate
