"""Complete REST API for dashboard, preferences, shifts, monitoring, bookings, and notifications."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.booking.service import booking_service, is_auto_booking_effective
from app.core.config import settings
from app.db.models import (
    BookingAttempt,
    MonitorConfig,
    MonitorLog,
    NotificationLog,
    PreferenceProfile,
    ShiftHistoryEvent,
    ShiftRecord,
)
from app.db.schemas import (
    BookingAttemptOut,
    BookingConfirmRequest,
    BookingRequest,
    DashboardSummary,
    MonitorConfigUpdate,
    MonitorLogOut,
    NotificationOut,
    PreferencesSchema,
    ShiftOut,
)
from app.db.session import get_db
from app.monitoring.service import monitoring_engine
from app.notifications.telegram import notification_service
from app.portal.base import PlaywrightUnavailableError

router = APIRouter(prefix="/api")


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "NHSP My:Bank Shift Assistant"}


@router.get("/dashboard", response_model=DashboardSummary)
def get_dashboard(db: Session = Depends(get_db)) -> DashboardSummary:
    cfg = db.get(MonitorConfig, 1)
    if not cfg:
        raise HTTPException(status_code=500, detail="Monitor configuration missing.")

    avail_count = db.scalar(
        select(func.count(ShiftRecord.id)).where(ShiftRecord.availability_status == "available")
    ) or 0
    match_count = db.scalar(
        select(func.count(ShiftRecord.id)).where(
            ShiftRecord.availability_status == "available", ShiftRecord.is_match.is_(True)
        )
    ) or 0
    booked_count = db.scalar(
        select(func.count(ShiftRecord.id)).where(ShiftRecord.availability_status == "booked")
    ) or 0
    notif_count = db.scalar(select(func.count(NotificationLog.id))) or 0

    recent_shifts = db.scalars(
        select(ShiftRecord)
        .where(ShiftRecord.availability_status == "available")
        .order_by(desc(ShiftRecord.is_match), desc(ShiftRecord.match_score), desc(ShiftRecord.first_seen_at))
        .limit(20)
    ).all()
    booked_shifts = db.scalars(
        select(ShiftRecord)
        .where(ShiftRecord.availability_status == "booked")
        .order_by(desc(ShiftRecord.updated_at))
        .limit(20)
    ).all()
    recent_notifications = db.scalars(
        select(NotificationLog).order_by(desc(NotificationLog.created_at)).limit(20)
    ).all()
    recent_bookings = db.scalars(
        select(BookingAttempt).order_by(desc(BookingAttempt.created_at)).limit(20)
    ).all()

    locations = sorted(
        {
            loc
            for loc in db.scalars(select(ShiftRecord.location_name)).all()
            if loc and loc.strip()
        }
    )
    wards = sorted(
        {
            ward
            for ward in db.scalars(select(ShiftRecord.ward_name)).all()
            if ward and ward.strip()
        }
    )

    return DashboardSummary(
        monitoring_status="Running" if cfg.is_running else "Paused",
        is_running=cfg.is_running,
        portal_connected=cfg.portal_connected,
        auth_status=cfg.auth_status,
        last_check_at=cfg.last_check_at,
        last_success_at=cfg.last_success_at,
        next_check_at=cfg.next_check_at,
        last_error=cfg.last_error,
        consecutive_failures=cfg.consecutive_failures,
        poll_interval_seconds=cfg.poll_interval_seconds,
        lookahead_days=cfg.lookahead_days,
        use_mock_portal=settings.use_mock_portal,
        auto_booking_policy_allowed=settings.auto_booking_allowed_by_policy,
        auto_booking_master_switch=settings.auto_booking_master_switch,
        auto_booking_enabled=cfg.auto_booking_enabled,
        auto_booking_effective=is_auto_booking_effective(db),
        telegram_configured=bool(settings.telegram_bot_token.strip() and (cfg.telegram_chat_id_override or settings.telegram_chat_id).strip()),
        telegram_enabled=cfg.telegram_enabled,
        available_shifts_count=avail_count,
        matching_shifts_count=match_count,
        booked_shifts_count=booked_count,
        notifications_count=notif_count,
        recent_shifts=recent_shifts,
        booked_shifts=booked_shifts,
        recent_notifications=recent_notifications,
        recent_bookings=recent_bookings,
        known_locations=locations,
        known_wards=wards,
        raw_config={
            "portal_login_url": settings.portal_login_url,
            "min_poll_interval_seconds": settings.min_poll_interval_seconds,
            "telegram_chat_id_override": cfg.telegram_chat_id_override or "",
        },
    )


@router.get("/preferences", response_model=PreferencesSchema)
def get_preferences(db: Session = Depends(get_db)) -> PreferencesSchema:
    prefs = db.get(PreferenceProfile, 1)
    if not prefs:
        raise HTTPException(status_code=404, detail="Preferences not initialized.")
    return prefs


@router.put("/preferences", response_model=PreferencesSchema)
async def update_preferences(payload: PreferencesSchema, db: Session = Depends(get_db)) -> PreferencesSchema:
    prefs = db.get(PreferenceProfile, 1)
    if not prefs:
        raise HTTPException(status_code=404, detail="Preferences not initialized.")

    data = payload.model_dump(exclude={"updated_at"})
    for key, value in data.items():
        if key == "priority_weights" and isinstance(value, dict):
            setattr(prefs, key, value)
        elif key == "custom_time_ranges":
            setattr(prefs, key, [dict(r) for r in value])
        else:
            setattr(prefs, key, value)

    db.commit()
    db.refresh(prefs)
    monitoring_engine.rematch_all_shifts(db)
    cfg = db.get(MonitorConfig, 1)
    if cfg and cfg.is_running:
        await monitoring_engine.notify_pending_matches(db)
    return prefs


@router.get("/shifts", response_model=list[ShiftOut])
def list_shifts(
    status: str = Query(default="available"),
    matches_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[ShiftRecord]:
    stmt = select(ShiftRecord)
    if status != "all":
        stmt = stmt.where(ShiftRecord.availability_status == status)
    if matches_only:
        stmt = stmt.where(ShiftRecord.is_match.is_(True))
    stmt = stmt.order_by(
        desc(ShiftRecord.is_match),
        desc(ShiftRecord.match_score),
        ShiftRecord.shift_date,
        ShiftRecord.start_time,
    )
    return list(db.scalars(stmt).all())


@router.get("/shifts/{shift_uid}/history")
def get_shift_history(shift_uid: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    events = db.scalars(
        select(ShiftHistoryEvent)
        .where(ShiftHistoryEvent.shift_uid == shift_uid)
        .order_by(desc(ShiftHistoryEvent.created_at))
    ).all()
    return [
        {
            "id": e.id,
            "shift_uid": e.shift_uid,
            "event_type": e.event_type,
            "details": e.details,
            "created_at": e.created_at,
        }
        for e in events
    ]


@router.post("/monitor/start")
def start_monitor() -> dict[str, Any]:
    return monitoring_engine.start_monitoring()


@router.post("/monitor/stop")
def stop_monitor() -> dict[str, Any]:
    return monitoring_engine.stop_monitoring()


@router.post("/monitor/check-now")
async def check_now() -> dict[str, Any]:
    return await monitoring_engine.run_poll_cycle()


@router.put("/monitor/config")
def update_monitor_config(payload: MonitorConfigUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = db.get(MonitorConfig, 1)
    if not cfg:
        raise HTTPException(status_code=500, detail="Monitor configuration missing.")

    if payload.poll_interval_seconds is not None:
        safe = max(payload.poll_interval_seconds, settings.min_poll_interval_seconds)
        cfg.poll_interval_seconds = safe
        monitoring_engine.update_interval(safe)
    if payload.lookahead_days is not None:
        cfg.lookahead_days = payload.lookahead_days
    if payload.auto_booking_enabled is not None:
        if payload.auto_booking_enabled and not (
            settings.auto_booking_allowed_by_policy and settings.auto_booking_master_switch
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "Automatic booking is locked OFF by policy. Both "
                    "NHSP_AUTO_BOOKING_ALLOWED_BY_POLICY=true and "
                    "NHSP_AUTO_BOOKING_MASTER_SWITCH=true are required."
                ),
            )
        cfg.auto_booking_enabled = payload.auto_booking_enabled
    if payload.telegram_enabled is not None:
        cfg.telegram_enabled = payload.telegram_enabled
    if payload.telegram_chat_id_override is not None:
        cfg.telegram_chat_id_override = payload.telegram_chat_id_override.strip() or None

    db.commit()
    db.refresh(cfg)
    return {
        "poll_interval_seconds": cfg.poll_interval_seconds,
        "lookahead_days": cfg.lookahead_days,
        "auto_booking_enabled": cfg.auto_booking_enabled,
        "telegram_enabled": cfg.telegram_enabled,
    }


@router.get("/monitor/logs", response_model=list[MonitorLogOut])
def get_monitor_logs(limit: int = Query(default=80, ge=1, le=500), db: Session = Depends(get_db)) -> list[MonitorLog]:
    return list(
        db.scalars(select(MonitorLog).order_by(desc(MonitorLog.created_at)).limit(limit)).all()
    )


@router.get("/portal/status")
async def portal_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        status = await monitoring_engine.portal.check_session()
    except PlaywrightUnavailableError as exc:
        status_dict = {"connected": False, "status": "login_required", "message": str(exc)}
        cfg = db.get(MonitorConfig, 1)
        if cfg:
            cfg.portal_connected = False
            cfg.auth_status = "login_required"
            cfg.last_error = str(exc)
            db.commit()
        return status_dict

    cfg = db.get(MonitorConfig, 1)
    if cfg:
        cfg.portal_connected = status.connected
        cfg.auth_status = status.status
        db.commit()
    return {
        "connected": status.connected,
        "status": status.status,
        "message": status.message,
        "use_mock_portal": settings.use_mock_portal,
    }


@router.post("/portal/login")
async def portal_manual_login(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Open a visible Chromium window for manual authentication directly on NHSP."""
    try:
        status = await monitoring_engine.portal.start_manual_login(timeout_seconds=300)
    except PlaywrightUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    cfg = db.get(MonitorConfig, 1)
    if cfg:
        cfg.portal_connected = status.connected
        cfg.auth_status = status.status
        if status.connected:
            cfg.last_error = None
        db.commit()
    return {"connected": status.connected, "status": status.status, "message": status.message}


@router.post("/portal/logout")
async def portal_logout(db: Session = Depends(get_db)) -> dict[str, str]:
    await monitoring_engine.portal.clear_session()
    monitoring_engine.stop_monitoring()
    cfg = db.get(MonitorConfig, 1)
    if cfg:
        cfg.portal_connected = False
        cfg.auth_status = "login_required"
        db.commit()
    return {"status": "disconnected", "message": "Local portal session cleared."}


@router.get("/bookings", response_model=list[BookingAttemptOut])
def list_bookings(db: Session = Depends(get_db)) -> list[BookingAttempt]:
    return list(
        db.scalars(select(BookingAttempt).order_by(desc(BookingAttempt.created_at)).limit(100)).all()
    )


@router.post("/bookings/assisted")
async def create_assisted_booking(
    payload: BookingRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        return await booking_service.initiate_assisted_booking(
            db, monitoring_engine.portal, payload.shift_uid
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/bookings/{attempt_id}/confirm", response_model=BookingAttemptOut)
async def confirm_assisted_booking(
    attempt_id: int, payload: BookingConfirmRequest, db: Session = Depends(get_db)
) -> BookingAttempt:
    try:
        return await booking_service.confirm_assisted_booking(
            db,
            attempt_id=attempt_id,
            confirmed=payload.confirmed,
            portal_confirmation_ref=payload.portal_confirmation_ref,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bookings/auto/{shift_uid}", response_model=BookingAttemptOut)
async def attempt_auto_booking(shift_uid: str, db: Session = Depends(get_db)) -> BookingAttempt:
    shift = db.scalar(select(ShiftRecord).where(ShiftRecord.shift_uid == shift_uid))
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found.")
    return await booking_service.attempt_automatic_booking(db, shift)


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)
) -> list[NotificationLog]:
    return list(
        db.scalars(
            select(NotificationLog).order_by(desc(NotificationLog.created_at)).limit(limit)
        ).all()
    )


@router.post("/notifications/test")
async def send_test_notification(db: Session = Depends(get_db)) -> dict[str, Any]:
    return await notification_service.send(
        db,
        event_type="test",
        title="Test Notification — NHSP Assistant",
        body=(
            "NHSP My:Bank Shift Assistant alert test succeeded!\n"
            "You will receive instant alerts here whenever a matching shift appears."
        ),
        action_url=settings.portal_login_url,
        action_label="Open NHSP My:Bank",
    )


@router.get("/notifications/telegram/verify")
async def verify_telegram_bot(db: Session = Depends(get_db)) -> dict[str, Any]:
    return await notification_service.verify_telegram(db)


@router.post("/notifications/telegram/detect-chat-id")
async def detect_telegram_chat_id(db: Session = Depends(get_db)) -> dict[str, Any]:
    res = await notification_service.detect_latest_chat_id()
    if res.get("ok") and res.get("chat_id"):
        cfg = db.get(MonitorConfig, 1)
        if cfg:
            cfg.telegram_chat_id_override = res["chat_id"]
            cfg.telegram_enabled = True
            db.commit()
    return res
