{#
  Columns that the reports write the same way in many tables. The parity queries use them, so that a table of a
  report is rebuilt with the names that the comparison expects.
#}

{# A count out of a number, as `report.share` writes it: count, of, share, and the 95% Wilson interval. #}
{% macro share_columns(successes, n, name) -%}
    {{ successes }} as {{ name }}_count,
    {{ n }} as {{ name }}_of,
    {{ ratio(successes, n) }} as {{ name }}_share,
    {{ wilson_low(to_number(successes), to_number(n)) }} as {{ name }}_low,
    {{ wilson_high(to_number(successes), to_number(n)) }} as {{ name }}_high
{%- endmacro %}

{# A weighted share with its interval on the effective number of tasks, as `evaluation.weighted_share` writes it. #}
{% macro weighted_share_columns(share, effective_tasks, name) -%}
    {{ share }} as {{ name }}_share,
    {{ wilson_low(share ~ ' * ' ~ effective_tasks, effective_tasks) }} as {{ name }}_low,
    {{ wilson_high(share ~ ' * ' ~ effective_tasks, effective_tasks) }} as {{ name }}_high
{%- endmacro %}

{# How many values there are, and their mean. An answer that reports no value is left out of both. #}
{% macro mean_columns(expression, name) -%}
    count({{ expression }}) as {{ name }}_n,
    avg({{ to_number(expression) }}) as {{ name }}_mean
{%- endmacro %}

{#
  The 95% interval of a mean of paired differences, as `evaluation.paired` writes it: the mean plus or minus
  z * s / sqrt(n), where s is the standard deviation with n - 1 in the divisor. The sum of squared differences
  is enough to compute s: sum((d - mean)^2) = sum(d^2) - n * mean^2.
#}
{% macro paired_bound(mean, squares, n, side) -%}
    {{ mean }} {% if side == 'low' %}-{% else %}+{% endif %} {{ var('wilson_z') }} * sqrt(
        ({{ squares }} - {{ n }} * {{ mean }} * {{ mean }}) / ({{ n }} - 1) / {{ n }}
    )
{%- endmacro %}

{#
  Everything `report.arm_row` says about one arm on one group of answers, without its medians and other quantiles.
  The query that calls it reads `fct_answers` and groups it.
#}
{% macro arm_row_columns() -%}
    count(*) as tasks,
    {{ share_columns(whole_sum('quality'), 'count(*)', 'quality') }},
    {{ mean_columns("case when status = 'succeeded' then input_tokens end", 'input_tokens') }},
    {{ mean_columns("case when status = 'succeeded' then output_tokens end", 'output_tokens') }},
    {{ mean_columns("case when status = 'succeeded' then thinking_tokens end", 'thinking_tokens') }},
    {{ mean_columns("case when status = 'succeeded' then output_tokens - thinking_tokens end", 'visible_tokens') }},
    {{ mean_columns("case when status = 'succeeded' then list_cost_usd end", 'list_cost_usd') }},
    {{ mean_columns("case when status = 'succeeded' then billed_cost_usd end", 'billed_cost_usd') }},
    {{ share_columns(
        count_where("status = 'succeeded' and has_thought"), count_where("status = 'succeeded'"), 'thought'
    ) }},
    {{ share_columns(count_where('is_cut_off'), 'count(*)', 'truncated') }},
    {{ share_columns(count_where('is_refused'), 'count(*)', 'refused') }},
    {{ share_columns(count_where('is_unreadable'), 'count(*)', 'unparsed') }},
    {{ share_columns(
        whole_sum('attempts') ~ ' - ' ~ count_where("status = 'succeeded'"), whole_sum('attempts'), 'api_errors'
    ) }}
{%- endmacro %}
