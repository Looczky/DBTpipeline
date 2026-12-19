SELECT code, rate_date, mid
FROM {{ ref('stg_rates') }}
WHERE mid <= 0
