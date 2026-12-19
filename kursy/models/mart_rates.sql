{% if target.name == 'databricks' %}
    {{ config(schema='marts') }}
{% endif %}

select
    code,
    count(*) as observations,
    round(avg(mid), 4) as avg_pln
from {{ ref('stg_rates') }}
group by code
