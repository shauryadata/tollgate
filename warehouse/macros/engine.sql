{#
  Everything that may differ between engines is in this file, so that Gate 3B has one place to change when the
  project moves to Databricks and to Snowflake. The models call these macros and name no type themselves.
#}

{% macro number_type() %}double{% endmacro %}

{% macro count_type() %}bigint{% endmacro %}

{% macro text_type() %}varchar{% endmacro %}

{# A landed cell is text, and an empty cell is an empty text. #}
{% macro text_or_null(column) %}nullif({{ column }}, ''){% endmacro %}

{% macro as_number(column) %}cast(nullif({{ column }}, '') as {{ number_type() }}){% endmacro %}

{# A file may write a whole number as 750.0, so it goes through a number first. #}
{% macro as_count(column) -%}
    cast(cast(nullif({{ column }}, '') as {{ number_type() }}) as {{ count_type() }})
{%- endmacro %}

{% macro as_flag(column) -%}
    case lower({{ column }}) when 'true' then true when 'false' then false end
{%- endmacro %}

{# The files write a moment as 2026-12-23T16:18:07Z or with +00:00. Both are UTC. #}
{% macro as_moment(column) -%}
    cast(replace(replace(replace(nullif({{ column }}, ''), 'T', ' '), 'Z', ''), '+00:00', '') as timestamp)
{%- endmacro %}

{% macro day_of(moment) %}cast({{ moment }} as date){% endmacro %}

{% macro to_number(expression) %}cast({{ expression }} as {{ number_type() }}){% endmacro %}

{% macro to_text(expression) %}cast({{ expression }} as {{ text_type() }}){% endmacro %}

{# A count of the rows that meet a condition. `filter (where ...)` is not in every engine. #}
{% macro count_where(condition) -%}
    cast(sum(case when {{ condition }} then 1 else 0 end) as {{ count_type() }})
{%- endmacro %}

{# A sum of whole numbers. Some engines widen the type of such a sum, and a contract fixes the type. #}
{% macro whole_sum(expression) %}cast(sum({{ expression }}) as {{ count_type() }}){% endmacro %}

{#
  A division that gives null and not an error when the divisor is 0, and never divides two whole numbers.
  It is in brackets, so that a ratio of two ratios divides what it says.
#}
{% macro ratio(numerator, denominator) -%}
    ({{ to_number(numerator) }} / nullif({{ to_number(denominator) }}, 0))
{%- endmacro %}
