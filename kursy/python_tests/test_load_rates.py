import pytest
from pydantic import ValidationError
from extract_rates import ExchangeRate


def test_missing_mid():
    data = {
        "effectiveDate": "2026-12-18",
        "no": "245/A/NBP/2026"
    }

    with pytest.raises(ValidationError):
        ExchangeRate.model_validate(data)

def test_mid_below_zero():
    data = {
        "effectiveDate": "2026-12-18",
        "no": "245/A/NBP/2026",
        "mid": -1.23
    }

    with pytest.raises(ValidationError):
        ExchangeRate.model_validate(data)


def test_replay_saved_batch(tmp_path, monkeypatch):
    import json

    import duckdb
    import httpx

    import extract_rates
    import load_rates

    monkeypatch.setattr(extract_rates, "LANDING_DIR", tmp_path)
    monkeypatch.setattr(load_rates, "DB_PATH", tmp_path / "test.duckdb")

    def get_response(url, **kwargs):
        code = url.split("/")[-4].upper()
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "code": code,
                "currency": code,
                "rates": [{"effectiveDate": "2026-12-18", "mid": 4.2, "no": "1/A"}],
            },
        )

    with monkeypatch.context() as mock:
        mock.setattr(httpx, "get", get_response)
        eur = extract_rates.extract_rates(extract_rates.ExchangeType.EUR)
        usd = extract_rates.extract_rates(extract_rates.ExchangeType.USD)

    payload = json.loads(eur.read_bytes())
    assert payload["rates"][0]["no"] == "1/A"
    assert load_rates.load_files([eur, usd]) == 2

    def snapshot():
        with duckdb.connect(load_rates.DB_PATH, read_only=True) as conn:
            return conn.sql("select * from raw.rates order by code").fetchall()

    initial = snapshot()
    assert [row[0] for row in initial] == ["EUR", "USD"]
    assert load_rates.load_files([eur, usd]) == 2
    assert snapshot() == initial

    payload["rates"][0]["mid"] = 4.5
    corrected = eur.with_name("eur_20990101T000000000000Z.json")
    corrected.write_text(json.dumps(payload))
    invalid = usd.with_name("usd_20990101T000000000000Z.json")
    invalid.write_text("{}")
    with pytest.raises(ValidationError):
        load_rates.load_files([corrected, invalid])
    assert snapshot() == initial

    load_rates.load_files([corrected])
    load_rates.load_files([eur, usd])
    assert snapshot()[0][2] == 4.5
