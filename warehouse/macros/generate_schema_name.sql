{#- Use the schema name exactly as configured (staging, marts...) instead of dbt's default
    "<target_schema>_<custom_schema>" (main_staging). Cleaner names for a single-env project. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}
