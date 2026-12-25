-- Every mart and every column of a mart has a description. The contracts make sure that every column is listed, and
-- this test makes sure that none is listed without words. A row here is a mart or a column that says nothing.
{% set silent = [] %}
{% if execute %}
    {% for node in graph.nodes.values() %}
        {% if node.resource_type == 'model' and node.fqn[1] == 'marts' %}
            {% if not node.description %}
                {% do silent.append(node.name) %}
            {% endif %}
            {% for column in node.columns.values() %}
                {% if not column.description %}
                    {% do silent.append(node.name ~ '.' ~ column.name) %}
                {% endif %}
            {% endfor %}
        {% endif %}
    {% endfor %}
{% endif %}

select without_words.mart_or_column
from (
    {% for name in silent %}
        select '{{ name }}' as mart_or_column
        {% if not loop.last %}union all{% endif %}
    {% else %}
        select cast(null as {{ text_type() }}) as mart_or_column
    {% endfor %}
) as without_words
where without_words.mart_or_column is not null
