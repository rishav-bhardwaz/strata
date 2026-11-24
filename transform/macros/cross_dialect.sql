{#-
  Cross-engine helpers. Raw tables store list and object fields as JSON
  (DuckDB JSON / Postgres JSONB); models go through these macros instead of
  calling engine functions directly, so every model runs on both engines.
  Add an engine by adding `<adapter>__<macro>` implementations.
-#}

{% macro json_array_first(column) -%}
    {{ return(adapter.dispatch('json_array_first', 'strata')(column)) }}
{%- endmacro %}
{% macro duckdb__json_array_first(column) -%} json_extract_string({{ column }}, '$[0]') {%- endmacro %}
{% macro postgres__json_array_first(column) -%} ({{ column }} ->> 0) {%- endmacro %}


{% macro json_array_length(column) -%}
    {{ return(adapter.dispatch('json_array_length', 'strata')(column)) }}
{%- endmacro %}
{% macro duckdb__json_array_length(column) -%} coalesce(json_array_length({{ column }}), 0) {%- endmacro %}
{% macro postgres__json_array_length(column) -%} coalesce(jsonb_array_length({{ column }}), 0) {%- endmacro %}


{% macro json_array_join(column, separator=', ') -%}
    {{ return(adapter.dispatch('json_array_join', 'strata')(column, separator)) }}
{%- endmacro %}
{% macro duckdb__json_array_join(column, separator) -%}
    nullif(array_to_string(from_json({{ column }}, '["VARCHAR"]'), '{{ separator }}'), '')
{%- endmacro %}
{% macro postgres__json_array_join(column, separator) -%}
    (select nullif(string_agg(value, '{{ separator }}'), '') from jsonb_array_elements_text({{ column }}))
{%- endmacro %}


{#- lower-case, strip punctuation, collapse whitespace: the same on both engines -#}
{% macro normalize_text(expression) -%}
    nullif(trim(regexp_replace(lower(coalesce({{ expression }}, '')), '[^a-z0-9]+', ' ', 'g')), '')
{%- endmacro %}


{% macro hash_key(expressions) -%}
    md5({% for e in expressions %}coalesce(cast({{ e }} as {{ dbt.type_string() }}), '<null>'){% if not loop.last %} || '|' || {% endif %}{% endfor %})
{%- endmacro %}


{% macro days_ago(timestamp_expression, days) -%}
    {{ timestamp_expression }} - interval '{{ days }} days'
{%- endmacro %}
