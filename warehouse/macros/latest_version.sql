{#- raw.<table> keeps every version of a row. Return only the newest version per key. -#}
{% macro latest_version(source_relation, key) %}
    select * from {{ source_relation }}
    qualify row_number() over (partition by {{ key }} order by updated_at desc, _loaded_at desc) = 1
{% endmacro %}
