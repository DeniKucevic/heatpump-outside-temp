# heatpump-api

A public, read-only API for outdoor temperatures measured by a heat pump's sensor
(one reading per minute), summarised per day and per hour.

## Run locally

```bash
uv sync
uv run fastapi dev
```

Then open http://127.0.0.1:8000/docs for the interactive documentation.

The API reads a SQLite database. By default it uses `data/outdoor.db`, which is included in the repo
(timestamps and outdoor temperatures only);
set `HISTORY_DB` to use another file:

```bash
HISTORY_DB=/path/to/history.db uv run fastapi dev
```

## Endpoints

| Endpoint | Description |
|---|---|
| `GET /days` | Daily summaries, newest first. Filters: `from`, `to`; paging: `limit`, `offset` |
| `GET /days/latest` | The most recent day with readings |
| `GET /days/{day}` | Summary for one day (`YYYY-MM-DD`) |
| `GET /days/{day}/hourly` | Hour-by-hour summary for one day |
| `GET /stats` | All-time statistics: date range, coldest and warmest readings |

## Project layout

```
src/heatpump_api/
├── api.py     # FastAPI app: routes, validation, HTTP errors (entry point: `app`)
├── db.py      # SQL queries, read-only access to the database
└── models.py  # Pydantic models: the shape of every response
```

## Development

```bash
uv run ruff check     # lint
uv run ruff format    # format
uv run pytest         # tests
```
