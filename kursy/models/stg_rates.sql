select
    upper(trim(code)) as code,
    cast(rate_date as date) as rate_date,
    cast(mid as decimal(12, 4)) as mid
{% if target.name == 'databricks' %}
from {{ ref('raw_rates') }}
{% else %}
from {{ source('nbp', 'rates') }}
{% endif %}
