{#
  The Wilson interval of a share, as `tollgate.live.report.wilson` computes it:
    share  = successes / n
    center = (share + z^2 / (2 n)) / (1 + z^2 / n)
    half   = z / (1 + z^2 / n) * sqrt(share (1 - share) / n + z^2 / (4 n^2))
  The bounds are cut at 0 and 1, and there is no interval when n is 0.
  `successes` and `n` are SQL expressions of the number type. In a pooled row n is the effective number of tasks.
#}

{% macro wilson_bound(successes, n, side) %}
{%- set z = var('wilson_z') -%}
{%- set z2 = z * z -%}
{%- set s = '(' ~ successes ~ ')' -%}
{%- set m = '(' ~ n ~ ')' -%}
case
    when {{ m }} is null or {{ m }} = 0 then null
    else
        {% if side == 'low' %}greatest(0.0, {% else %}least(1.0, {% endif %}
            ({{ s }} / {{ m }} + {{ z2 }} / (2 * {{ m }})) / (1 + {{ z2 }} / {{ m }})
            {% if side == 'low' %}-{% else %}+{% endif %} {{ z }} / (1 + {{ z2 }} / {{ m }})
            * sqrt({{ s }} / {{ m }} * (1 - {{ s }} / {{ m }}) / {{ m }} + {{ z2 }} / (4 * {{ m }} * {{ m }}))
        )
end
{%- endmacro %}

{% macro wilson_low(successes, n) %}{{ wilson_bound(successes, n, 'low') }}{% endmacro %}

{% macro wilson_high(successes, n) %}{{ wilson_bound(successes, n, 'high') }}{% endmacro %}
