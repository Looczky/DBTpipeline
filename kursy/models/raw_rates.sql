{{
    config(
        enabled=(target.name == 'databricks'),
        schema='raw',
        alias='rates',
        materialized='incremental',
        file_format='delta',
        incremental_strategy='merge',
        unique_key=['code', 'rate_date']
    )
}}

with recent_files as (
    select code, rates, loaded_at
    from {{ ref('int_nbp_rates') }}

    {% if is_incremental() %}
    where loaded_at >= (
        select coalesce(max(loaded_at) - interval 3 days, timestamp '1970-01-01 00:00:00')
        from {{ this }}
    )
    {% endif %}
),

observations as (
    select
        code,
        cast(rate.effectiveDate as date) as rate_date,
        cast(rate.mid as decimal(12, 4)) as mid,
        loaded_at
    from recent_files,
    lateral explode(recent_files.rates) as unpacked(rate)

    {% if not is_incremental() %}
    -- The initial Parquet export includes dates missing from the JSON archive.
    union all

    select code, rate_date, mid, loaded_at
    from read_files(
        '/Volumes/kursy/raw/landing/rates_history.parquet',
        format => 'parquet'
    )
    {% endif %}
),

latest as (
    select code, rate_date, mid, loaded_at
    from observations

    qualify row_number() over (
        partition by code, rate_date
        order by loaded_at desc
    ) = 1
)

select
    incoming.code,
    incoming.rate_date,
    incoming.mid,
    incoming.loaded_at
from latest as incoming

{% if is_incremental() %}
-- Remember the most recent observation even if the price stayed the same.
left join {{ this }} as existing
    on incoming.code = existing.code
    and incoming.rate_date = existing.rate_date

where existing.loaded_at is null
   or incoming.loaded_at > existing.loaded_at
{% endif %}
