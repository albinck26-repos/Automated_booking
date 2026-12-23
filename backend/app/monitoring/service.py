"""APScheduler-based continuous monitoring engine with backoff and duplicate prevention."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    MonitorConfig,
    MonitorLog,
    PreferenceProfile,
    ShiftHistoryEvent,
    ShiftRecord,
)
from app.db import session as db_session
from app.matching.engine import (
    ShiftCandidate,
    compute_duration_hours,
    evaluate_shift,
    make_shift_uid,
)
from app.notifications.telegram import format_match_message, notification_service
from app.portal.base import (
    PlaywrightUnavailableError,
    PortalClient,
    PortalError,
    PortalNetworkError,
    SessionExpiredError,
)
from app.portal.mock_portal import MockNHSPPortalClient
from app.portal.nhsp_portal import NHSPPortalClient

logger = logging.getLogger(__name__)


def _log_event(db: Session, level: str, message: str, component: str = "monitor") -> None:
    db.add(MonitorLog(level=level, component=component, message=message))
    db.commit()
    getattr(logger, level.lower(), logger.info)(f"[{component}] {message}")


def create_portal_client() -> PortalClient:
    if settings.use_mock_portal:
        logger.info("Using MockNHSPPortalClient (NHSP_USE_MOCK_PORTAL=true).")
        return MockNHSPPortalClient()
    return NHSPPortalClient()


class MonitoringEngine:
    """Manages periodic shift checks, matching, deduplication, and session recovery."""

    def __init__(self, portal: PortalClient | None = None) -> None:
        self.portal: PortalClient = portal or create_portal_client()
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self._poll_lock = asyncio.Lock()
        self._job_id = "nhsp_shift_poll"
        self._started = False

    def startup(self) -> None:
        """Start scheduler and recover monitoring state after application restart."""
        if not self._started:
            self.scheduler.start()
            self._started = True
        with db_session.SessionLocal() as db:
            cfg = db.get(MonitorConfig, 1)
            if cfg and cfg.is_running:
                self._schedule_job(cfg.poll_interval_seconds)
                _log_event(db, "INFO", "Recovered active monitoring schedule after restart.")

    def shutdown(self) -> None:
        """Gracefully stop scheduler without losing persisted state."""
        if self._started and self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            self._started = False

    def _schedule_job(self, interval_seconds: int) -> None:
        safe_interval = max(interval_seconds, settings.min_poll_interval_seconds)
        first_run = datetime.now(timezone.utc) + timedelta(seconds=2)
        if self.scheduler.get_job(self._job_id):
            self.scheduler.remove_job(self._job_id)
        self.scheduler.add_job(
            self.run_poll_cycle,
            "interval",
            seconds=safe_interval,
            id=self._job_id,
            max_instances=1,
            coalesce=True,
            replace_existing=True,
            next_run_time=first_run,
        )
        with db_session.SessionLocal() as db:
            cfg = db.get(MonitorConfig, 1)
            if cfg:
                cfg.next_check_at = first_run
                db.commit()

    def _reschedule_next_run(self, next_run: datetime, interval_seconds: int) -> None:
        safe_interval = max(interval_seconds, settings.min_poll_interval_seconds)
        if self.scheduler.get_job(self._job_id):
            self.scheduler.remove_job(self._job_id)
        self.scheduler.add_job(
            self.run_poll_cycle,
            "interval",
            seconds=safe_interval,
            id=self._job_id,
            max_instances=1,
            coalesce=True,
            replace_existing=True,
            next_run_time=next_run,
        )

    def start_monitoring(self) -> dict[str, Any]:
        with db_session.SessionLocal() as db:
            cfg = db.get(MonitorConfig, 1)
            if not cfg:
                raise RuntimeError("Monitor configuration missing.")
            cfg.is_running = True
            cfg.consecutive_failures = 0
            cfg.last_error = None
            interval = max(cfg.poll_interval_seconds, settings.min_poll_interval_seconds)
            cfg.poll_interval_seconds = interval
            db.commit()
            _log_event(db, "INFO", f"Monitoring started (interval: {interval}s).")
        if self._started:
            self._schedule_job(interval)
        return {"status": "running", "poll_interval_seconds": interval}

    def stop_monitoring(self) -> dict[str, Any]:
        if self._started and self.scheduler.get_job(self._job_id):
            self.scheduler.remove_job(self._job_id)
        with db_session.SessionLocal() as db:
            cfg = db.get(MonitorConfig, 1)
            if cfg:
                cfg.is_running = False
                cfg.next_check_at = None
                db.commit()
            _log_event(db, "INFO", "Monitoring paused by user.")
        return {"status": "paused"}

    def update_interval(self, interval_seconds: int) -> None:
        safe_interval = max(interval_seconds, settings.min_poll_interval_seconds)
        with db_session.SessionLocal() as db:
            cfg = db.get(MonitorConfig, 1)
            if cfg and cfg.is_running and self._started:
                self._schedule_job(safe_interval)

    def rematch_all_shifts(self, db: Session) -> dict[str, int]:
        """Re-evaluate all available shifts after preferences are updated."""
        prefs = db.get(PreferenceProfile, 1)
        if not prefs:
            return {"evaluated": 0, "matched": 0}
        shifts = db.scalars(
            select(ShiftRecord).where(ShiftRecord.availability_status == "available")
        ).all()
        matched_count = 0
        for s in shifts:
            result = evaluate_shift(
                ShiftCandidate(
                    shift_uid=s.shift_uid,
                    booking_ref=s.booking_ref,
                    shift_date=s.shift_date,
                    start_time=s.start_time,
                    end_time=s.end_time,
                    duration_hours=s.duration_hours,
                    location_name=s.location_name,
                    ward_name=s.ward_name,
                    trust_name=s.trust_name,
                    shift_type=s.shift_type,
                    hourly_pay=s.hourly_pay,
                    gross_pay=s.gross_pay,
                    overlaps_existing=s.overlaps_existing,
                    is_early_adopter=s.is_early_adopter,
                ),
                prefs,
            )
            s.is_match = result.is_match
            s.match_score = result.match_score
            s.priority_label = result.priority_label
            s.match_reasons = result.match_reasons
            s.failed_reasons = result.failed_reasons
            if result.is_match:
                matched_count += 1
        db.commit()
        return {"evaluated": len(shifts), "matched": matched_count}

    async def notify_pending_matches(self, db: Session) -> int:
        """Dispatch alerts for any available, matching shifts not yet notified."""
        pending = db.scalars(
            select(ShiftRecord).where(
                ShiftRecord.availability_status == "available",
                ShiftRecord.is_match.is_(True),
                ShiftRecord.notified.is_(False),
            )
        ).all()
        sent_count = 0
        for record in pending:
            title, body = format_match_message(record)
            result = await notification_service.send(
                db,
                event_type="new_match",
                shift_uid=record.shift_uid,
                title=title,
                body=body,
                action_url=record.portal_url,
                action_label="Open Shift on NHSP",
            )
            if result.get("delivered_all_enabled", True):
                record.notified = True
                sent_count += 1
        if sent_count:
            db.commit()
        return sent_count

    async def run_poll_cycle(self) -> dict[str, Any]:
        """Execute one polite monitoring check with deduplication and error handling."""
        if self._poll_lock.locked():
            return {"skipped": True, "reason": "poll_already_in_progress"}

        async with self._poll_lock:
            now = datetime.now(timezone.utc)
            with db_session.SessionLocal() as db:
                cfg = db.get(MonitorConfig, 1)
                prefs = db.get(PreferenceProfile, 1)
                if not cfg or not prefs:
                    return {"error": "Configuration missing"}

                cfg.last_check_at = now
                db.commit()

                try:
                    raw_shifts = await self.portal.fetch_available_shifts(
                        lookahead_days=cfg.lookahead_days
                    )
                except SessionExpiredError as exc:
                    cfg.portal_connected = False
                    cfg.auth_status = "expired"
                    cfg.is_running = False
                    cfg.next_check_at = None
                    cfg.last_error = str(exc)
                    db.commit()
                    if self._started and self.scheduler.get_job(self._job_id):
                        self.scheduler.remove_job(self._job_id)
                    _log_event(db, "WARNING", f"Session expired — monitoring paused: {exc}")
                    await notification_service.send(
                        db,
                        event_type="session_expired",
                        title="NHSP Session Expired",
                        body=(
                            "Monitoring has been paused because your NHSP My:Bank session expired. "
                            "Please open the dashboard and sign in again."
                        ),
                    )
                    return {"ok": False, "auth_expired": True, "error": str(exc)}
                except (PlaywrightUnavailableError, PortalNetworkError, PortalError, Exception) as exc:
                    cfg.consecutive_failures = (cfg.consecutive_failures or 0) + 1
                    cfg.last_error = str(exc)
                    cfg.auth_status = "error" if not isinstance(exc, PlaywrightUnavailableError) else "login_required"
                    backoff = min(
                        cfg.poll_interval_seconds * (2 ** min(cfg.consecutive_failures, 4)),
                        settings.max_backoff_seconds,
                    )
                    next_run = now + timedelta(seconds=backoff)
                    cfg.next_check_at = next_run
                    db.commit()
                    if self._started and cfg.is_running:
                        self._reschedule_next_run(next_run, cfg.poll_interval_seconds)
                    _log_event(
                        db,
                        "ERROR",
                        f"Poll failed (attempt #{cfg.consecutive_failures}, retry in {backoff}s): {exc}",
                    )
                    # Notify on first failure and every 5th consecutive failure to avoid alert spam.
                    if cfg.consecutive_failures == 1 or cfg.consecutive_failures % 5 == 0:
                        await notification_service.send(
                            db,
                            event_type="monitor_error",
                            title="Shift Monitoring Error",
                            body=f"Could not fetch shifts from portal: {exc}\nNext retry in {backoff}s.",
                        )
                    return {"ok": False, "error": str(exc), "retry_after_seconds": backoff}

                # Successful portal check!
                cfg.portal_connected = True
                cfg.auth_status = "connected"
                cfg.last_success_at = now
                cfg.last_error = None
                cfg.consecutive_failures = 0
                cfg.next_check_at = (
                    now + timedelta(seconds=cfg.poll_interval_seconds) if cfg.is_running else None
                )

                seen_uids: set[str] = set()
                new_count = 0
                match_count = 0
                newly_notified = 0
                to_notify: list[ShiftRecord] = []

                for raw in raw_shifts:
                    uid = make_shift_uid(
                        raw.booking_ref,
                        raw.shift_date,
                        raw.start_time,
                        raw.end_time,
                        raw.location_name,
                    )
                    seen_uids.add(uid)
                    duration = compute_duration_hours(raw.start_time, raw.end_time)
                    candidate = ShiftCandidate(
                        shift_uid=uid,
                        booking_ref=raw.booking_ref or uid,
                        shift_date=raw.shift_date,
                        start_time=raw.start_time,
                        end_time=raw.end_time,
                        duration_hours=duration,
                        location_name=raw.location_name,
                        ward_name=raw.ward_name,
                        trust_name=raw.trust_name,
                        shift_type=raw.shift_type,
                        hourly_pay=raw.hourly_pay,
                        gross_pay=raw.gross_pay,
                        overlaps_existing=raw.overlaps_existing,
                        is_early_adopter=raw.is_early_adopter,
                    )
                    match = evaluate_shift(candidate, prefs)
                    if match.is_match:
                        match_count += 1

                    existing = db.scalar(select(ShiftRecord).where(ShiftRecord.shift_uid == uid))
                    if existing is None:
                        record = ShiftRecord(
                            shift_uid=uid,
                            booking_ref=raw.booking_ref or uid,
                            assignment_code=raw.assignment_code,
                            trust_name=raw.trust_name,
                            location_name=raw.location_name,
                            ward_name=raw.ward_name,
                            shift_date=raw.shift_date,
                            start_time=raw.start_time,
                            end_time=raw.end_time,
                            duration_hours=duration,
                            shift_type=raw.shift_type,
                            hourly_pay=raw.hourly_pay,
                            gross_pay=raw.gross_pay,
                            is_range_request=raw.is_range_request,
                            overlaps_existing=raw.overlaps_existing,
                            is_early_adopter=raw.is_early_adopter,
                            induction_required=raw.induction_required,
                            notes=raw.notes,
                            portal_url=raw.portal_url,
                            raw_metadata=raw.raw_metadata,
                            availability_status="available",
                            is_match=match.is_match,
                            match_score=match.match_score,
                            priority_label=match.priority_label,
                            match_reasons=match.match_reasons,
                            failed_reasons=match.failed_reasons,
                            notified=False,
                            first_seen_at=now,
                            last_seen_at=now,
                        )
                        db.add(record)
                        db.flush()
                        db.add(
                            ShiftHistoryEvent(
                                shift_uid=uid,
                                event_type="detected",
                                details={
                                    "score": match.match_score,
                                    "is_match": match.is_match,
                                },
                            )
                        )
                        new_count += 1
                        if match.is_match:
                            to_notify.append(record)
                    else:
                        was_unavailable = existing.availability_status == "unavailable"
                        existing.last_seen_at = now
                        existing.hourly_pay = raw.hourly_pay
                        existing.gross_pay = raw.gross_pay
                        existing.overlaps_existing = raw.overlaps_existing
                        existing.is_early_adopter = raw.is_early_adopter
                        existing.is_match = match.is_match
                        existing.match_score = match.match_score
                        existing.priority_label = match.priority_label
                        existing.match_reasons = match.match_reasons
                        existing.failed_reasons = match.failed_reasons
                        if existing.availability_status != "booked":
                            existing.availability_status = "available"
                        if was_unavailable:
                            db.add(
                                ShiftHistoryEvent(
                                    shift_uid=uid,
                                    event_type="reappeared",
                                    details={"score": match.match_score},
                                )
                            )
                        # Always queue any currently matching shift that hasn't been notified yet
                        # (covers newly matched shifts after preference edits and failed-push retries).
                        if match.is_match and not existing.notified:
                            to_notify.append(existing)

                # Mark previously available shifts that vanished from portal as unavailable.
                previously_available = db.scalars(
                    select(ShiftRecord).where(ShiftRecord.availability_status == "available")
                ).all()
                removed_count = 0
                for prev in previously_available:
                    if prev.shift_uid not in seen_uids:
                        prev.availability_status = "unavailable"
                        removed_count += 1
                        db.add(
                            ShiftHistoryEvent(
                                shift_uid=prev.shift_uid,
                                event_type="unavailable",
                                details={},
                            )
                        )

                db.commit()

                # Notify once per shift; only mark notified when all enabled channels succeed
                # (so transient Telegram failures automatically retry on the next poll).
                for record in to_notify:
                    if not record.notified:
                        title, body = format_match_message(record)
                        result = await notification_service.send(
                            db,
                            event_type="new_match",
                            shift_uid=record.shift_uid,
                            title=title,
                            body=body,
                            action_url=record.portal_url,
                            action_label="Open Shift on NHSP",
                        )
                        if result.get("delivered_all_enabled", True):
                            record.notified = True
                            newly_notified += 1
                        else:
                            _log_event(
                                db,
                                "WARNING",
                                f"Alert for {record.booking_ref} will retry next poll (Telegram delivery failed).",
                                component="telegram",
                            )
                if newly_notified:
                    db.commit()

                _log_event(
                    db,
                    "INFO",
                    f"Checked portal: {len(raw_shifts)} available, {new_count} new, "
                    f"{match_count} matching, {newly_notified} notified, {removed_count} removed.",
                )

                return {
                    "ok": True,
                    "available_count": len(raw_shifts),
                    "new_count": new_count,
                    "matching_count": match_count,
                    "notified_count": newly_notified,
                    "removed_count": removed_count,
                }


monitoring_engine = MonitoringEngine()
