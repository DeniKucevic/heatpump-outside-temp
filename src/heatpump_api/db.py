"""
Read-only access to the heat pump history database.

The database has one table, `h`, with one row per minute.
We only use two columns:
    ts       INTEGER  Unix timestamp (seconds since 1970-01-01 UTC)
    outdoor  REAL     Outdoor temperature in °C, whole degrees (can be NULL)

Days and hours are in the local timezone of the machine running the code,
both in Python (datetime) and in SQLite ('localtime').
"""

import os
import sqlite3
from datetime import date, datetime, time, timedelta

from .models import DayHourly, DaySummary, HourSummary, Reading, Stats

DB_PATH = os.environ.get("HISTORY_DB", "data/history-copy.db")

# SQL expression that turns `ts` into a local calendar day, e.g. '2026-12-05'
LOCAL_DAY = "date(ts, 'unixepoch', 'localtime')"

# Largest integer SQLite can store: used as "no upper limit"
MAX_TS = 2**63 - 1


def connect(db_path: str = DB_PATH) -> sqlite3.Connection:
    """
    Open the database read-only.

    check_same_thread=False: FastAPI may open the connection in one thread and
    use it in another. That's safe here because each request gets its own
    connection and nothing else touches it.
    """
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # rows can be read by column name: row["readings"]
    return conn


def day_to_timestamps(day: date) -> tuple[int, int]:
    """
    Turn a calendar day into a [start, end) range of Unix timestamps.

    start is that day at 00:00 local time, end is the next day at 00:00.
    """
    start = datetime.combine(day, time.min)
    end = start + timedelta(days=1)
    return int(start.timestamp()), int(end.timestamp())


def _to_reading(row: sqlite3.Row) -> Reading:
    # .astimezone() adds the local UTC offset, e.g. 2026-12-02T06:14:00+01:00
    return Reading(
        time=datetime.fromtimestamp(row["ts"]).astimezone(), temp=row["outdoor"]
    )


def get_day(conn: sqlite3.Connection, day: date) -> DaySummary | None:
    """Summary for one day, or None if there are no readings that day."""
    start, end = day_to_timestamps(day)
    row = conn.execute(
        """
        SELECT MIN(outdoor) AS min_temp,
               AVG(outdoor) AS avg_temp,
               MAX(outdoor) AS max_temp,
               COUNT(outdoor) AS readings
        FROM h
        WHERE ts >= ? AND ts < ?
        """,
        (start, end),
    ).fetchone()

    if row["readings"] == 0:
        return None

    return DaySummary(
        day=day,
        min_temp=row["min_temp"],
        avg_temp=round(row["avg_temp"], 1),
        max_temp=row["max_temp"],
        readings=row["readings"],
    )


def get_latest_day(conn: sqlite3.Connection) -> DaySummary | None:
    """Summary for the most recent day that has readings (may still be in progress)."""
    row = conn.execute(
        "SELECT MAX(ts) AS ts FROM h WHERE outdoor IS NOT NULL"
    ).fetchone()
    if row["ts"] is None:
        return None
    return get_day(conn, date.fromtimestamp(row["ts"]))


def list_days(
    conn: sqlite3.Connection,
    first: date | None,
    last: date | None,
    limit: int,
    offset: int,
) -> tuple[list[DaySummary], int]:
    """
    Day summaries between `first` and `last` (both included), newest first.

    Returns (one page of days, total number of matching days).
    """
    start = day_to_timestamps(first)[0] if first else 0
    end = day_to_timestamps(last)[1] if last else MAX_TS

    total = conn.execute(
        f"""
        SELECT COUNT(DISTINCT {LOCAL_DAY})
        FROM h
        WHERE ts >= ? AND ts < ? AND outdoor IS NOT NULL
        """,
        (start, end),
    ).fetchone()[0]

    # LOCAL_DAY is our own constant, not user input, so putting it in the
    # f-string is safe. Values from the user always go through `?`.
    rows = conn.execute(
        f"""
        SELECT {LOCAL_DAY} AS day,
               MIN(outdoor) AS min_temp,
               AVG(outdoor) AS avg_temp,
               MAX(outdoor) AS max_temp,
               COUNT(outdoor) AS readings
        FROM h
        WHERE ts >= ? AND ts < ? AND outdoor IS NOT NULL
        GROUP BY day
        ORDER BY day DESC
        LIMIT ? OFFSET ?
        """,
        (start, end, limit, offset),
    ).fetchall()

    days = [
        DaySummary(
            day=date.fromisoformat(row["day"]),
            min_temp=row["min_temp"],
            avg_temp=round(row["avg_temp"], 1),
            max_temp=row["max_temp"],
            readings=row["readings"],
        )
        for row in rows
    ]
    return days, total


def get_hourly(conn: sqlite3.Connection, day: date) -> DayHourly | None:
    """Hour-by-hour summary of one day, or None if there are no readings."""
    start, end = day_to_timestamps(day)
    rows = conn.execute(
        """
        SELECT CAST(strftime('%H', ts, 'unixepoch', 'localtime') AS INTEGER) AS hour,
               MIN(outdoor) AS min_temp,
               AVG(outdoor) AS avg_temp,
               MAX(outdoor) AS max_temp,
               COUNT(outdoor) AS readings
        FROM h
        WHERE ts >= ? AND ts < ? AND outdoor IS NOT NULL
        GROUP BY hour
        ORDER BY hour
        """,
        (start, end),
    ).fetchall()

    if not rows:
        return None

    hours = [
        HourSummary(
            hour=row["hour"],
            min_temp=row["min_temp"],
            avg_temp=round(row["avg_temp"], 1),
            max_temp=row["max_temp"],
            readings=row["readings"],
        )
        for row in rows
    ]
    return DayHourly(day=day, hours=hours)


def get_stats(conn: sqlite3.Connection) -> Stats | None:
    """All-time statistics, or None if the database has no readings."""
    totals = conn.execute(
        f"""
        SELECT MIN(ts) AS first_ts,
               MAX(ts) AS last_ts,
               COUNT(outdoor) AS readings,
               AVG(outdoor) AS avg_temp,
               COUNT(DISTINCT {LOCAL_DAY}) AS days
        FROM h
        WHERE outdoor IS NOT NULL
        """
    ).fetchone()

    if totals["readings"] == 0:
        return None

    # ORDER BY ..., ts ASC: if the record temperature happened several times,
    # take the first time.
    coldest = conn.execute(
        "SELECT ts, outdoor FROM h WHERE outdoor IS NOT NULL ORDER BY outdoor ASC, ts ASC LIMIT 1"
    ).fetchone()
    warmest = conn.execute(
        "SELECT ts, outdoor FROM h WHERE outdoor IS NOT NULL ORDER BY outdoor DESC, ts ASC LIMIT 1"
    ).fetchone()

    return Stats(
        first_day=date.fromtimestamp(totals["first_ts"]),
        last_day=date.fromtimestamp(totals["last_ts"]),
        days_with_data=totals["days"],
        total_readings=totals["readings"],
        avg_temp=round(totals["avg_temp"], 1),
        coldest=_to_reading(coldest),
        warmest=_to_reading(warmest),
    )
