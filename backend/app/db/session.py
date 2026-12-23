"""SQLite engine management, WAL initialization, and default row seeding."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.models import Base, MonitorConfig, PreferenceProfile

DEFAULT_PREFERENCES = {
    "id": 1,
    "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    "specific_dates": [],
    "date_range_start": None,
    "date_range_end": None,
    "excluded_dates": [],
    "earliest_start_time": "07:00",
    "latest_start_time": "09:00",
    "preferred_end_time": None,
    "min_duration_hours": 6.0,
    "max_duration_hours": 12.5,
    "shift_presets": [],
    "custom_time_ranges": [],
    "preferred_locations": [],
    "excluded_locations": [],
    "preferred_wards": [],
    "excluded_wards": [],
    "shift_types": [],
    "min_hourly_pay": None,
    "hide_overlapping": True,
    "hide_early_adopter_only": False,
    "matching_mode": "flexible",
    "optional_fields": ["pay", "shift_type"],
    "priority_weights": {
        "date": 8,
        "time": 8,
        "location": 9,
        "pay": 5,
        "duration": 7,
    },
    "min_match_score": 60,
}


def build_engine(db_path: Path | str | None = None) -> Engine:
    """Create a SQLite engine with foreign keys and WAL mode enabled."""
    target = Path(db_path) if db_path else settings.resolved_database_path
    target.parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(
        f"sqlite:///{target}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    return eng


engine: Engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def reconfigure_database(db_path: Path | str) -> None:
    """Rebind global engine and sessionmaker (primarily for isolated tests)."""
    global engine, SessionLocal
    engine.dispose()
    engine = build_engine(db_path)
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    init_db()


def init_db() -> None:
    """Create tables and seed default singleton preference and monitor rows."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.get(PreferenceProfile, 1) is None:
            db.add(PreferenceProfile(**DEFAULT_PREFERENCES))
        if db.get(MonitorConfig, 1) is None:
            db.add(
                MonitorConfig(
                    id=1,
                    is_running=False,
                    poll_interval_seconds=max(
                        settings.default_poll_interval_seconds,
                        settings.min_poll_interval_seconds,
                    ),
                    lookahead_days=30,
                    auto_booking_enabled=False,
                    telegram_enabled=settings.telegram_enabled,
                    portal_connected=False,
                    auth_status="connected" if settings.use_mock_portal else "login_required",
                )
            )
        db.commit()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
