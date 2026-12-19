import sys
from unittest.mock import Mock

import httpx
import pytest

import extract_rates


def test_fresh_responses_go_directly_to_volume(monkeypatch, tmp_path):
    client = Mock()
    create_client = Mock(return_value=client)
    responses = []

    def get_response(url, **kwargs):
        code = url.split("/")[-4].upper()
        payload = (
            '{"code":"%s", "currency":"%s", "rates":'
            '[{"effectiveDate":"2026-12-18","mid":4.2000,"no":"1"}]}'
            % (code, code)
        ).encode()
        responses.append(payload)

        return httpx.Response(200, request=httpx.Request("GET", url), content=payload)

    monkeypatch.setattr(extract_rates, "LANDING_DIR", tmp_path)
    monkeypatch.setattr(extract_rates, "create_client", create_client)
    monkeypatch.setattr(httpx, "get", get_response)
    monkeypatch.setattr(
        sys, "argv", ["extract_rates.py", "--target", "databricks", "--exchange", "EUR", "USD"]
    )

    extract_rates.main()

    create_client.assert_called_once_with()
    assert not list(tmp_path.iterdir())

    uploads = client.files.upload.call_args_list
    assert len(uploads) == 2

    for call, currency, payload in zip(uploads, ["eur", "usd"], responses, strict=True):
        destination, stream = call.args

        assert destination.startswith("/Volumes/kursy/raw/landing/nbp/")
        assert f"/{currency}_" in destination
        assert destination.endswith("Z.json")
        assert stream.read() == payload
        assert call.kwargs == {"overwrite": False}


def test_wrong_currency_is_rejected_before_upload(monkeypatch):
    client = Mock()
    response = httpx.Response(
        200,
        request=httpx.Request("GET", "https://api.nbp.pl"),
        json={
            "code": "USD",
            "currency": "dollar",
            "rates": [{"effectiveDate": "2026-12-18", "mid": 4.2, "no": "1"}],
        },
    )

    monkeypatch.setattr(httpx, "get", Mock(return_value=response))
    monkeypatch.setattr(extract_rates, "create_client", lambda: client)
    monkeypatch.setattr(sys, "argv", ["extract_rates.py", "--target", "databricks", "--exchange", "EUR"])

    with pytest.raises(ValueError, match="Expected EUR"):
        extract_rates.main()

    assert not client.mock_calls
