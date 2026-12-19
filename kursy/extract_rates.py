import argparse
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from volume import create_client, save_to_volume

API_URL = "https://api.nbp.pl/api"
LANDING_DIR = Path(__file__).resolve().parents[1] / "data" / "landing" / "nbp"
TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"


class ExchangeRate(BaseModel):
    effectiveDate: date
    mid: float = Field(ge=0)
    no: str


class RateExchangeResponse(BaseModel):
    code: str
    currency: str
    rates: list[ExchangeRate] = Field(min_length=1)


class ExchangeType(StrEnum):
    EUR = "eur"
    USD = "usd"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            for member in cls:
                if member.value == value.lower():
                    return member
        return None


def parse_rates(payload: bytes, exchange: ExchangeType) -> RateExchangeResponse:
    data = RateExchangeResponse.model_validate_json(payload)

    if data.code != exchange.value.upper():
        raise ValueError(f"Expected {exchange.name}, received {data.code}")

    if len({rate.effectiveDate for rate in data.rates}) != len(data.rates):
        raise ValueError(f"Duplicate publication dates for {data.code}")

    return data


def fetch_rates(exchange: ExchangeType) -> bytes:
    """Validate the response without changing the original JSON."""
    response = httpx.get(
        f"{API_URL}/exchangerates/rates/a/{exchange.value}/last/5/",
        params={"format": "json"},
        timeout=10,
    )
    response.raise_for_status()

    parse_rates(response.content, exchange)

    return response.content


def fetch_batch(exchange: ExchangeType) -> tuple[Path, bytes]:
    payload = fetch_rates(exchange)
    fetched_at = datetime.now(UTC)

    directory = fetched_at.date().isoformat()
    timestamp = fetched_at.strftime(TIMESTAMP_FORMAT)

    relative_path = Path(directory) / f"{exchange.value}_{timestamp}.json"

    return relative_path, payload


def save_locally(relative_path: Path, payload: bytes) -> Path:
    path = LANDING_DIR / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("xb") as file:
        file.write(payload)

    return path


def extract_rates(exchange: ExchangeType) -> Path:
    """Keep the local entry point used by the DuckDB pipeline."""
    relative_path, payload = fetch_batch(exchange)

    return save_locally(relative_path, payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch the latest five NBP rates.")
    parser.add_argument("--exchange", type=ExchangeType, nargs="+", required=True)
    parser.add_argument("--target", choices=["local", "databricks"], default="local")
    args = parser.parse_args()

    if args.target == "local":
        for exchange in args.exchange:
            print(extract_rates(exchange))
        return

    client = create_client()

    for exchange in args.exchange:
        relative_path, payload = fetch_batch(exchange)

        destination = save_to_volume(client, relative_path, payload)
        print(destination)


if __name__ == "__main__":
    main()
