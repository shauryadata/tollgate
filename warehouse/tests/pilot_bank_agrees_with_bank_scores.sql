-- Gate 2A exported the bank's answers to the calibration tasks, and Gate 2B exported them again with every other
-- task in use. The two files must say the same about the answers they share.
select
    pilot.task_id,
    pilot.model_id
from {{ ref('stg_pilot_bank') }} as pilot
left join {{ ref('stg_bank_scores') }} as bank
    on
        pilot.task_id = bank.task_id
        and pilot.model_id = bank.model_id
where
    bank.task_id is null
    or pilot.quality_bank <> bank.quality_bank
    or pilot.output_tokens <> bank.output_tokens
    or abs(pilot.cost_usd - bank.cost_usd) > {{ var('cost_tolerance') }} * bank.cost_usd
