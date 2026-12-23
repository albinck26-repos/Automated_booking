"""SQLAlchemy ORM models for preferences, shifts, monitoring, bookings, and logs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class PreferenceProfile(Base):
    """Singleton user preference configuration editable from the dashboard."""

    __tablename__ = "preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    working_days: Mapped[list[str]] = mapped_column(JSON, default=list)
    specific_dates: Mapped[list[str]] = mapped_column(JSON, default=list)
    date_range_start: Mapped[str | None] = mapped_column(String(10), nullable=True)
    date_range_end: Mapped[str | None] = mapped_column(String(10), nullable=True)
    excluded_dates: Mapped[list[str]] = mapped_column(JSON, default=list)

    earliest_start_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    latest_start_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    preferred_end_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    min_duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    shift_presets: Mapped[list[str]] = mapped_column(JSON, default=list)
    custom_time_ranges: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)

    preferred_locations: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_locations: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferred_wards: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_wards: Mapped[list[str]] = mapped_column(JSON, default=list)

    shift_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    min_hourly_pay: Mapped[float | None] = mapped_column(Float, nullable=True)
    hide_overlapping: Mapped[bool] = mapped_column(Boolean, default=True)
    hide_early_adopter_only: Mapped[bool] = mapped_column(Boolean, default=False)

    matching_mode: Mapped[str] = mapped_column(String(20), default="flexible")
    optional_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    priority_weights: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    min_match_score: Mapped[int] = mapped_column(Integer, default=60)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class MonitorConfig(Base):
    """Singleton monitoring engine configuration and live runtime state."""

    __tablename__ = "monitor_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    is_running: Mapped[bool] = mapped_column(Boolean, default=False)
    poll_interval_seconds: Mapped[int] = mapped_column(Integer, default=120)
    lookahead_days: Mapped[int] = mapped_column(Integer, default=30)
    auto_booking_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    telegram_chat_id_override: Mapped[str | None] = mapped_column(String(128), nullable=True)

    portal_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    auth_status: Mapped[str] = mapped_column(String(32), default="login_required")
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ShiftRecord(Base):
    """Detected shifts deduplicated by shift_uid (booking ref or deterministic key)."""

    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shift_uid: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    booking_ref: Mapped[str] = mapped_column(String(64), index=True)
    assignment_code: Mapped[str] = mapped_column(String(64), default="")
    trust_name: Mapped[str] = mapped_column(String(200), default="")
    location_name: Mapped[str] = mapped_column(String(200), index=True, default="")
    ward_name: Mapped[str] = mapped_column(String(200), default="")

    shift_date: Mapped[str] = mapped_column(String(10), index=True)
    start_time: Mapped[str] = mapped_column(String(5))
    end_time: Mapped[str] = mapped_column(String(5))
    duration_hours: Mapped[float] = mapped_column(Float, default=0.0)
    shift_type: Mapped[str] = mapped_column(String(64), default="Standard")

    hourly_pay: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_pay: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_range_request: Mapped[bool] = mapped_column(Boolean, default=False)
    overlaps_existing: Mapped[bool] = mapped_column(Boolean, default=False)
    is_early_adopter: Mapped[bool] = mapped_column(Boolean, default=False)
    induction_required: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    portal_url: Mapped[str] = mapped_column(String(500), default="")
    raw_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    availability_status: Mapped[str] = mapped_column(String(32), default="available", index=True)
    is_match: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    match_score: Mapped[float] = mapped_column(Float, default=0.0)
    priority_label: Mapped[str] = mapped_column(String(20), default="None")
    match_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    failed_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    notified: Mapped[bool] = mapped_column(Boolean, default=False)

    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ShiftHistoryEvent(Base):
    """Availability and lifecycle history for each shift."""

    __tablename__ = "shift_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shift_uid: Mapped[str] = mapped_column(
        String(128), ForeignKey("shifts.shift_uid", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BookingAttempt(Base):
    """Audit trail of assisted handoffs and any policy-authorized booking attempts."""

    __tablename__ = "booking_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shift_uid: Mapped[str] = mapped_column(
        String(128), ForeignKey("shifts.shift_uid", ondelete="CASCADE"), index=True
    )
    booking_ref: Mapped[str] = mapped_column(String(64), index=True)
    mode: Mapped[str] = mapped_column(String(20), default="assisted")
    status: Mapped[str] = mapped_column(String(40), index=True)
    message: Mapped[str] = mapped_column(Text, default="")
    portal_confirmation_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationLog(Base):
    """History of notifications sent via dashboard or Telegram."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    shift_uid: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(20), default="dashboard")
    status: Mapped[str] = mapped_column(String(20), default="sent")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MonitorLog(Base):
    """Structured monitoring engine operational logs shown in the dashboard."""

    __tablename__ = "monitor_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    component: Mapped[str] = mapped_column(String(64), default="monitor")
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
