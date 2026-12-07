"""
The FastAPI app: routes, input validation and HTTP errors.

Run it locally with:
    uv run fastapi dev src/heatpump_api/api.py
then open http://127.0.0.1:8000/docs
"""

import sqlite3
from collections.abc import Iterator
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from fastapi.responses import RedirectResponse

from . import db
from .models import DayHourly, DayPage, DaySummary, ErrorMessage, Stats

app = FastAPI(
    title="Heat Pump Outdoor Temperature API",
    description=(
        "Outdoor temperatures measured by a heat pump's sensor, one reading per minute, "
        "summarised per day and per hour. Temperatures are in °C, whole degrees. "
        "Days and hours are in the server's local time (CET/CEST)."
    ),
    version="0.1.0",
)

NOT_FOUND = {404: {"model": ErrorMessage, "description": "No readings found"}}


def get_db() -> Iterator[sqlite3.Connection]:
    """
    Dependency: open a database connection for one request, close it afterwards.

    FastAPI runs the code before `yield`, hands `conn` to the route, and runs
    the `finally` block after the response is sent, even if the route raised an error.
    """
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


# A reusable type: "a sqlite3 connection that FastAPI gets from get_db()"
DB = Annotated[sqlite3.Connection, Depends(get_db)]

# A reusable type for a day in the URL path. FastAPI parses "2026-12-05" into a
# date, and returns 422 automatically for anything that isn't a valid date.
DayParam = Annotated[
    date, Path(description="Day in YYYY-MM-DD format", examples=["2026-12-05"])
]


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Send visitors of the bare URL to the interactive docs."""
    return RedirectResponse(url="/docs")


@app.get("/days", tags=["days"])
def list_days(
    conn: DB,
    # `from` is a Python keyword, so the variable is `from_` and the alias
    # makes the URL parameter `?from=...`
    from_: Annotated[
        date | None,
        Query(alias="from", description="First day to include (YYYY-MM-DD)"),
    ] = None,
    to: Annotated[
        date | None, Query(description="Last day to include (YYYY-MM-DD)")
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Days per page (1-100)")
    ] = 30,
    offset: Annotated[int, Query(ge=0, description="Number of days to skip")] = 0,
) -> DayPage:
    """
    Daily summaries, newest first, with optional date range and pagination.

    Example: `/days?from=2026-11-01&to=2026-11-30&limit=10&offset=10`
    gives the 11th to 20th most recent days of November.
    """
    if from_ and to and from_ > to:
        raise HTTPException(
            status_code=422, detail=f"'from' ({from_}) must not be after 'to' ({to})"
        )

    days, total = db.list_days(conn, from_, to, limit, offset)
    return DayPage(items=days, total=total, limit=limit, offset=offset)


# Order matters: this route must be declared BEFORE /days/{day}. Otherwise
# FastAPI would try to read "latest" as a date and return 422.
@app.get("/days/latest", tags=["days"], responses=NOT_FOUND)
def latest_day(conn: DB) -> DaySummary:
    """The most recent day with readings. If that's today, it's still in progress."""
    summary = db.get_latest_day(conn)
    if summary is None:
        raise HTTPException(status_code=404, detail="No readings in the database")
    return summary


@app.get("/days/{day}", tags=["days"], responses=NOT_FOUND)
def get_day(conn: DB, day: DayParam) -> DaySummary:
    """Summary for one day."""
    summary = db.get_day(conn, day)
    if summary is None:
        raise HTTPException(status_code=404, detail=f"No readings for {day}")
    return summary


@app.get("/days/{day}/hourly", tags=["days"], responses=NOT_FOUND)
def get_day_hourly(conn: DB, day: DayParam) -> DayHourly:
    """Hour-by-hour summary for one day. Hours without readings are left out."""
    hourly = db.get_hourly(conn, day)
    if hourly is None:
        raise HTTPException(status_code=404, detail=f"No readings for {day}")
    return hourly


@app.get("/stats", tags=["stats"], responses=NOT_FOUND)
def get_stats(conn: DB) -> Stats:
    """All-time statistics: date range, number of readings, coldest and warmest moments."""
    stats = db.get_stats(conn)
    if stats is None:
        raise HTTPException(status_code=404, detail="No readings in the database")
    return stats
