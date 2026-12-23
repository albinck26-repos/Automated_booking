"""Pydantic v2 request/response schemas with strict validation."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

VALID_DAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]
VALID_PRESETS = ["morning", "afternoon", "night", "custom"]
VALID_SHIFT_TYPES = ["Standard", "On Call", "Sleep In", "Programmed Activity"]
VALID_MATCH_MODES = Literal["strict", "flexible", "priority"]
VALID_OPTIONAL_FIELDS = {"days", "dates", "time", "duration", "location", "ward", "shift_type", "pay"}
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _validate_hhmm(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not TIME_RE.match(value):
        raise ValueError(f"Invalid time '{value}'. Expected HH:MM (24-hour).")
    return value


def _validate_iso_date(value: str) -> str:
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid date '{value}'. Expected YYYY-MM-DD.") from exc
    return value


class TimeRange(BaseModel):
    start: str
    end: str

    @field_validator("start", "end")
    @classmethod
    def check_time(cls, v: str) -> str:
        res = _validate_hhmm(v)
        if res is None:
            raise ValueError("Time range start/end cannot be empty.")
        return res


class PriorityWeights(BaseModel):
    date: int = Field(default=8, ge=0, le=10)
    time: int = Field(default=8, ge=0, le=10)
    location: int = Field(default=9, ge=0, le=10)
    pay: int = Field(default=5, ge=0, le=10)
    duration: int = Field(default=7, ge=0, le=10)


class PreferencesSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    working_days: list[str] = Field(default_factory=lambda: VALID_DAYS[:5])
    specific_dates: list[str] = Field(default_factory=list)
    date_range_start: str | None = None
    date_range_end: str | None = None
    excluded_dates: list[str] = Field(default_factory=list)

    earliest_start_time: str | None = "07:00"
    latest_start_time: str | None = "09:00"
    preferred_end_time: str | None = None
    min_duration_hours: float | None = Field(default=6.0, ge=0.5, le=24.0)
    max_duration_hours: float | None = Field(default=12.5, ge=0.5, le=24.0)
    shift_presets: list[str] = Field(default_factory=list)
    custom_time_ranges: list[TimeRange] = Field(default_factory=list)

    preferred_locations: list[str] = Field(default_factory=list)
    excluded_locations: list[str] = Field(default_factory=list)
    preferred_wards: list[str] = Field(default_factory=list)
    excluded_wards: list[str] = Field(default_factory=list)

    shift_types: list[str] = Field(default_factory=list)
    min_hourly_pay: float | None = Field(default=None, ge=0.0, le=500.0)
    hide_overlapping: bool = True
    hide_early_adopter_only: bool = False

    matching_mode: VALID_MATCH_MODES = "flexible"
    optional_fields: list[str] = Field(default_factory=lambda: ["pay", "shift_type"])
    priority_weights: PriorityWeights = Field(default_factory=PriorityWeights)
    min_match_score: int = Field(default=60, ge=0, le=100)
    updated_at: datetime | None = None

    @field_validator("working_days")
    @classmethod
    def check_days(cls, v: list[str]) -> list[str]:
        invalid = [d for d in v if d not in VALID_DAYS]
        if invalid:
            raise ValueError(f"Invalid weekdays: {invalid}")
        return list(dict.fromkeys(v))

    @field_validator("specific_dates", "excluded_dates")
    @classmethod
    def check_dates(cls, v: list[str]) -> list[str]:
        return sorted(set(_validate_iso_date(d) for d in v if d))

    @field_validator("date_range_start", "date_range_end")
    @classmethod
    def check_opt_date(cls, v: str | None) -> str | None:
        if not v:
            return None
        return _validate_iso_date(v)

    @field_validator("earliest_start_time", "latest_start_time", "preferred_end_time")
    @classmethod
    def check_opt_time(cls, v: str | None) -> str | None:
        return _validate_hhmm(v)

    @field_validator("shift_presets")
    @classmethod
    def check_presets(cls, v: list[str]) -> list[str]:
        invalid = [p for p in v if p not in VALID_PRESETS]
        if invalid:
            raise ValueError(f"Invalid shift presets: {invalid}")
        return list(dict.fromkeys(v))

    @field_validator("optional_fields")
    @classmethod
    def check_optional_fields(cls, v: list[str]) -> list[str]:
        invalid = [f for f in v if f not in VALID_OPTIONAL_FIELDS]
        if invalid:
            raise ValueError(f"Invalid optional fields: {invalid}")
        return list(dict.fromkeys(v))

    @field_validator(
        "preferred_locations", "excluded_locations", "preferred_wards", "excluded_wards", "shift_types"
    )
    @classmethod
    def strip_strings(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(item.strip() for item in v if item and item.strip()))

    @model_validator(mode="after")
    def check_ranges(self) -> "PreferencesSchema":
        if self.date_range_start and self.date_range_end:
            if self.date_range_start > self.date_range_end:
                raise ValueError("date_range_start must be on or before date_range_end.")
        if (
            self.min_duration_hours is not None
            and self.max_duration_hours is not None
            and self.min_duration_hours > self.max_duration_hours
        ):
            raise ValueError("min_duration_hours cannot exceed max_duration_hours.")
        return self


class MonitorConfigUpdate(BaseModel):
    poll_interval_seconds: int | None = Field(default=None, ge=30, le=3600)
    lookahead_days: int | None = Field(default=None, ge=1, le=90)
    auto_booking_enabled: bool | None = None
    telegram_enabled: bool | None = None
    telegram_chat_id_override: str | None = None


class ShiftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shift_uid: str
    booking_ref: str
    assignment_code: str
    trust_name: str
    location_name: str
    ward_name: str
    shift_date: str
    start_time: str
    end_time: str
    duration_hours: float
    shift_type: str
    hourly_pay: float | None
    gross_pay: float | None
    is_range_request: bool
    overlaps_existing: bool
    is_early_adopter: bool
    induction_required: bool
    notes: str
    portal_url: str
    availability_status: str
    is_match: bool
    match_score: float
    priority_label: str
    match_reasons: list[str]
    failed_reasons: list[str]
    notified: bool
    first_seen_at: datetime
    last_seen_at: datetime


class BookingAttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shift_uid: str
    booking_ref: str
    mode: str
    status: str
    message: str
    portal_confirmation_ref: str | None
    created_at: datetime
    verified_at: datetime | None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    shift_uid: str | None
    channel: str
    status: str
    title: str
    body: str
    error_message: str | None
    created_at: datetime


class MonitorLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    level: str
    component: str
    message: str
    created_at: datetime


class BookingRequest(BaseModel):
    shift_uid: str
    confirm_manual_review: bool = False


class BookingConfirmRequest(BaseModel):
    portal_confirmation_ref: str = ""
    confirmed: bool = True
    note: str = ""


class DashboardSummary(BaseModel):
    monitoring_status: str
    is_running: bool
    portal_connected: bool
    auth_status: str
    last_check_at: datetime | None
    last_success_at: datetime | None
    next_check_at: datetime | None
    last_error: str | None
    consecutive_failures: int
    poll_interval_seconds: int
    lookahead_days: int
    use_mock_portal: bool
    auto_booking_policy_allowed: bool
    auto_booking_master_switch: bool
    auto_booking_enabled: bool
    auto_booking_effective: bool
    telegram_configured: bool
    telegram_enabled: bool
    available_shifts_count: int
    matching_shifts_count: int
    booked_shifts_count: int
    notifications_count: int
    recent_shifts: list[ShiftOut]
    booked_shifts: list[ShiftOut]
    recent_notifications: list[NotificationOut]
    recent_bookings: list[BookingAttemptOut]
    known_locations: list[str]
    known_wards: list[str]
    raw_config: dict[str, Any] = Field(default_factory=dict)
