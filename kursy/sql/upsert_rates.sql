INSERT INTO raw.rates (code, rate_date, mid, loaded_at)
SELECT code, rate_date, mid, loaded_at
FROM incoming_rates
ON CONFLICT (code, rate_date) DO UPDATE
SET mid = EXCLUDED.mid,
    loaded_at = EXCLUDED.loaded_at
WHERE raw.rates.mid IS DISTINCT FROM EXCLUDED.mid
  AND (raw.rates.loaded_at IS NULL OR EXCLUDED.loaded_at >= raw.rates.loaded_at);
