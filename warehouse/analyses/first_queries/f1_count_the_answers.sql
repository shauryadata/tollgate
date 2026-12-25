-- Question: How many answers does the warehouse hold?
-- Read it: One number. It is the number of rows of the three score files together.
select count(*) as answers
from {{ ref('fct_answers') }}
