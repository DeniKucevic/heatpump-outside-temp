"""
Pydantic models: the exact shape of every JSON response the API returns.

FastAPI uses these to validate responses and to build the /docs page.
"""

from datetime import date, datetime

from pydantic import BaseModel, Field


class DaySummary(BaseModel):
    """Outdoor temperature summary for one calendar day."""

    day: date = Field(description="Calendar day (local time)", examples=["2026-12-05"])
    min_temp: float = Field(
        description="Lowest temperature that day, °C", examples=[-2.0]
    )
    avg_temp: float = Field(
        description="Average temperature that day, °C", examples=[0.4]
    )
    max_temp: float = Field(
        description="Highest temperature that day, °C", examples=[3.0]
    )
    readings: int = Field(
        description="Number of readings (one per minute, so a full day is about 1440)",
        examples=[1440],
    )


class DayPage(BaseModel):
    """One page of day summaries, newest first."""

    items: list[DaySummary]
    total: int = Field(description="Total number of days matching the filter")
    limit: int = Field(description="Maximum number of items on this page")
    offset: int = Field(description="Number of items skipped before this page")


class HourSummary(BaseModel):
    """Outdoor temperature summary for one hour of a day."""

    hour: int = Field(ge=0, le=23, description="Hour of the day (local time), 0-23")
    min_temp: float = Field(description="Lowest temperature in this hour, °C")
    avg_temp: float = Field(description="Average temperature in this hour, °C")
    max_temp: float = Field(description="Highest temperature in this hour, °C")
    readings: int = Field(description="Number of readings in this hour (about 60)")


class DayHourly(BaseModel):
    """Hour-by-hour breakdown of one day."""

    day: date
    hours: list[HourSummary]


class Reading(BaseModel):
    """A single temperature reading at a point in time."""

    time: datetime = Field(description="When it was measured, with timezone offset")
    temp: float = Field(description="Temperature, °C")


class Stats(BaseModel):
    """All-time statistics over the whole dataset."""

    first_day: date
    last_day: date
    days_with_data: int
    total_readings: int
    avg_temp: float = Field(description="Average of all readings, °C")
    coldest: Reading = Field(
        description="The first time the lowest temperature was measured"
    )
    warmest: Reading = Field(
        description="The first time the highest temperature was measured"
    )


class ErrorMessage(BaseModel):
    """Body of an error response, e.g. 404."""

    detail: str = Field(examples=["No readings for 2030-01-01"])
