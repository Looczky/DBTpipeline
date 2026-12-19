# NBP Exchange Rates

A Prefect flow fetches the five most recent exchange rates for each currency (EUR and USD) from the National Bank of Poland (NBP) API. Pydantic validates the responses. dbt builds and tests `mart_rates`, a report showing the number of observations and the average rate in PLN for each currency.

## Run locally with DuckDB

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository root. The project uses Python 3.14. You can run it locally without a Databricks account.

```bash
uv sync --locked
uv run python kursy/pipeline.py --target dev
```

The pipeline saves the original JSON responses in `data/landing/nbp/` and writes the database to `kursy/kursy.duckdb`. Close any open connections to the database before running the pipeline again.

Run the Python tests offline with `uv run python -m pytest -q`.

## Run on Databricks

You need a SQL warehouse and access to the `kursy` catalog. Run the following in the Databricks SQL editor to create the schemas and volume.

```sql
CREATE SCHEMA IF NOT EXISTS kursy.raw;
CREATE SCHEMA IF NOT EXISTS kursy.staging;
CREATE SCHEMA IF NOT EXISTS kursy.marts;
CREATE VOLUME IF NOT EXISTS kursy.raw.landing;
```

The first build and every `--full-refresh` require `/Volumes/kursy/raw/landing/rates_history.parquet`. If the volume already contains an export with older rates, keep it. Otherwise, run the local pipeline first, then export the data with this command.

```bash
uv run python -c "import duckdb; duckdb.connect('kursy/kursy.duckdb', read_only=True).execute(\"COPY raw.rates TO 'rates_history.parquet' (FORMAT PARQUET)\")"
```

Use Catalog Explorer to upload `rates_history.parquet` to the root of the `kursy.raw.landing` volume.

Copy `kursy/.env.example` to `kursy/.env`. Under **SQL Warehouses → Connection details**, find the Server Hostname and HTTP Path. Enter both values in the file, omitting `https://` from the hostname.

```bash
uv run --env-file kursy/.env python kursy/pipeline.py --target databricks
```

Complete the OAuth sign-in in your browser. The report is available in `kursy.marts.mart_rates`.

If the upload succeeded but dbt failed, retry the build without fetching new data.

```bash
cd kursy
uv run --env-file .env dbt build --target databricks --select +mart_rates --profiles-dir .
```

## Prefect dashboard (optional)

Start the server in a separate terminal with `uv run prefect server start`. In the terminal where you run the pipeline, set `export PREFECT_API_URL=http://127.0.0.1:4200/api` before starting the flow. Open the [Prefect dashboard](http://127.0.0.1:4200) to monitor runs.
