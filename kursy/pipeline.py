import argparse
import subprocess
from pathlib import Path
from typing import Literal

from prefect import flow, get_run_logger, task

from extract_rates import ExchangeType, fetch_batch, save_locally
from load_rates import PROJECT_DIR, load_files
from volume import create_client, save_to_volume

type Batch = tuple[Path, bytes]
type Target = Literal["dev", "databricks"]


@task(task_run_name="Extract {exchange}", retries=3, retry_delay_seconds=10)
def extract_rates_task(exchange: ExchangeType) -> Batch:
    logger = get_run_logger()
    logger.info("Fetching %s rates from NBP", exchange.name)

    path, payload = fetch_batch(exchange)

    logger.info("Validated %s (%d bytes)", path.name, len(payload))
    return path, payload


@task(name="Save local JSON")
def save_local_task(batches: list[Batch]) -> list[Path]:
    return [save_locally(path, payload) for path, payload in batches]


@task(name="Load DuckDB", retries=2, retry_delay_seconds=5)
def load_rates_task(paths: list[Path]) -> int:
    rows = load_files(paths)
    get_run_logger().info("Processed %s rates in DuckDB", rows)

    return rows


@task(name="Upload to Databricks Volume", retries=2, retry_delay_seconds=5)
def upload_rates_task(batches: list[Batch]) -> None:
    client = create_client()
    logger = get_run_logger()

    for path, payload in batches:
        destination = save_to_volume(client, path, payload)
        logger.info("Confirmed JSON in %s", destination)


@task(task_run_name="dbt build ({target})")
def dbt_build(target: Target) -> None:
    command = [
        "dbt", "build",
        "--target", target,
        "--select", "+mart_rates",
        "--profiles-dir", ".",
    ]

    subprocess.run(command, cwd=PROJECT_DIR, check=True)


@flow(name="NBP Exchange Rates", flow_run_name="NBP - {target}")
def pipeline(target: Target = "dev") -> None:
    eur = extract_rates_task.submit(ExchangeType.EUR)
    usd = extract_rates_task.submit(ExchangeType.USD)

    batches = [eur.result(), usd.result()]

    if target == "databricks":
        upload_rates_task(batches)
    else:
        paths = save_local_task(batches)
        load_rates_task(paths)

    dbt_build(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the NBP pipeline with Prefect.")
    parser.add_argument("--target", choices=["dev", "databricks"], default="dev")
    args = parser.parse_args()

    pipeline(target=args.target)
