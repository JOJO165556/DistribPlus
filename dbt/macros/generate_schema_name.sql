{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set prefix = '' if target.name == 'prod' else target.schema ~ '_' -%}
    {{ prefix }}{{ (custom_schema_name or target.schema) | trim }}
{%- endmacro %}
