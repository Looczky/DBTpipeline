{{
    config(
        enabled=(target.name == 'databricks'),
        materialized='view'
    )
}}

-- One row per response. Keep the array intact until we filter the files.
with files as (
    select
        upper(trim(code)) as code,
        rates,
        _metadata.file_name as file_name
    from read_files(
        '/Volumes/kursy/raw/landing/nbp/',
        format => 'json',
        multiLine => true
    )
)

select
    code,
    rates,
    file_name,

    -- Example: eur_20261219T140455542937Z.json. Re-uploading preserves this UTC time.
    to_timestamp(
        replace(regexp_extract(file_name, '_([0-9]{8}T[0-9]{12}Z)[.]json$', 1), 'T', ' '),
        'yyyyMMdd HHmmssSSSSSSX'
    ) as loaded_at
from files
