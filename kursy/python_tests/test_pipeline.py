from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from databricks.sdk.errors import AlreadyExists

import pipeline
from extract_rates import ExchangeType
from volume import save_to_volume


@pytest.fixture
def steps(monkeypatch):
    tasks = Mock()
    for name in ("extract_rates_task", "save_local_task", "load_rates_task", "upload_rates_task", "dbt_build"):
        monkeypatch.setattr(pipeline, name, getattr(tasks, name))

    eur = Mock()
    usd = Mock()
    eur.result.return_value = (Path("eur.json"), b"eur")
    usd.result.return_value = (Path("usd.json"), b"usd")

    tasks.extract_rates_task.submit.side_effect = [eur, usd]
    return tasks


def test_databricks_waits_for_both_uploads(steps):
    pipeline.pipeline.fn("databricks")

    batches = [(Path("eur.json"), b"eur"), (Path("usd.json"), b"usd")]
    assert steps.mock_calls == [
        call.extract_rates_task.submit(ExchangeType.EUR),
        call.extract_rates_task.submit(ExchangeType.USD),
        call.upload_rates_task(batches),
        call.dbt_build("databricks"),
    ]


def test_upload_failure_stops_build(steps):
    steps.upload_rates_task.side_effect = OSError("Upload failed")

    with pytest.raises(OSError):
        pipeline.pipeline.fn("databricks")

    steps.dbt_build.assert_not_called()


def test_default_flow_stays_local(steps):
    pipeline.pipeline.fn()

    steps.upload_rates_task.assert_not_called()
    steps.load_rates_task.assert_called_once_with(steps.save_local_task.return_value)
    steps.dbt_build.assert_called_once_with("dev")


def test_repeated_upload_requires_identical_content():
    client = Mock()
    client.files.upload.side_effect = AlreadyExists("Exists")
    path = Path("2026-12-19/eur.json")

    client.files.download.return_value.contents = BytesIO(b"original")
    assert save_to_volume(client, path, b"original").endswith(str(path))

    client.files.download.return_value.contents = BytesIO(b"original")
    with pytest.raises(AlreadyExists):
        save_to_volume(client, path, b"different")
