"""Booking service: Assisted Booking (default) + strictly gated Automatic Booking checks."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import BookingAttempt, MonitorConfig, PreferenceProfile, ShiftHistoryEvent, ShiftRecord
from app.matching.engine import ShiftCandidate, evaluate_shift, shifts_overlap
from app.notifications.telegram import notification_service
from app.portal.base import PortalClient


def is_auto_booking_effective(db: Session) -> bool:
    """Automatic booking requires policy authorization + master switch + user toggle."""
    cfg = db.get(MonitorConfig, 1)
    return bool(
        settings.auto_booking_allowed_by_policy
        and settings.auto_booking_master_switch
        and cfg
        and cfg.auto_booking_enabled
    )


class BookingService:
    """Handles assisted booking handoffs, manual confirmations, and safety checks."""

    async def initiate_assisted_booking(
        self,
        db: Session,
        portal: PortalClient,
        shift_uid: str,
    ) -> dict[str, Any]:
        shift = db.scalar(select(ShiftRecord).where(ShiftRecord.shift_uid == shift_uid))
        if not shift:
            raise ValueError(f"Shift '{shift_uid}' not found.")

        if shift.availability_status == "booked":
            attempt = BookingAttempt(
                shift_uid=shift.shift_uid,
                booking_ref=shift.booking_ref,
                mode="assisted",
                status="duplicate_prevented",
                message="Shift is already marked as booked.",
            )
            db.add(attempt)
            db.commit()
            db.refresh(attempt)
            return {
                "attempt_id": attempt.id,
                "status": attempt.status,
                "message": attempt.message,
                "handoff_url": shift.portal_url,
            }

        handoff = await portal.open_assisted_handoff(
            {
                "booking_ref": shift.booking_ref,
                "shift_date": shift.shift_date,
                "portal_url": shift.portal_url,
            }
        )

        # Warn if it overlaps an existing booked shift.
        booked = db.scalars(
            select(ShiftRecord).where(ShiftRecord.availability_status == "booked")
        ).all()
        overlap_warning = next(
            (
                b.booking_ref
                for b in booked
                if b.shift_uid != shift.shift_uid
                and shifts_overlap(
                    shift.shift_date,
                    shift.start_time,
                    shift.end_time,
                    b.shift_date,
                    b.start_time,
                    b.end_time,
                )
            ),
            None,
        )

        message = handoff["message"]
        if overlap_warning:
            message += f" Warning: overlaps booked shift {overlap_warning}."

        attempt = BookingAttempt(
            shift_uid=shift.shift_uid,
            booking_ref=shift.booking_ref,
            mode="assisted",
            status="pending_confirmation",
            message=message,
        )
        db.add(attempt)
        db.add(
            ShiftHistoryEvent(
                shift_uid=shift.shift_uid,
                event_type="booking_attempt",
                details={"mode": "assisted", "status": "pending_confirmation"},
            )
        )
        db.commit()
        db.refresh(attempt)

        await notification_service.send(
            db,
            event_type="action_required",
            shift_uid=shift.shift_uid,
            title=f"Action Required: Confirm Booking {shift.booking_ref}",
            body=(
                f"Review and confirm your shift in the official NHSP My:Bank portal.\n"
                f"Ref: {shift.booking_ref} | {shift.location_name}\n"
                f"Date: {shift.shift_date} ({shift.start_time}–{shift.end_time})\n"
                f"Portal: {handoff['handoff_url']}"
            ),
        )

        return {
            "attempt_id": attempt.id,
            "status": attempt.status,
            "message": attempt.message,
            "handoff_url": handoff["handoff_url"],
            "overlap_warning": overlap_warning,
        }

    async def confirm_assisted_booking(
        self,
        db: Session,
        attempt_id: int,
        confirmed: bool,
        portal_confirmation_ref: str = "",
        note: str = "",
    ) -> BookingAttempt:
        attempt = db.get(BookingAttempt, attempt_id)
        if not attempt:
            raise ValueError(f"Booking attempt #{attempt_id} not found.")

        shift = db.scalar(select(ShiftRecord).where(ShiftRecord.shift_uid == attempt.shift_uid))
        now = datetime.now(timezone.utc)

        if confirmed:
            if not portal_confirmation_ref.strip():
                raise ValueError(
                    "Portal confirmation reference is required before marking a booking confirmed."
                )
            attempt.status = "confirmed"
            attempt.portal_confirmation_ref = portal_confirmation_ref.strip()
            attempt.verified_at = now
            attempt.message = note.strip() or "Confirmed manually against NHSP portal reference."
            if shift:
                shift.availability_status = "booked"
                db.add(
                    ShiftHistoryEvent(
                        shift_uid=shift.shift_uid,
                        event_type="booked",
                        details={"confirmation_ref": attempt.portal_confirmation_ref},
                    )
                )
            db.commit()
            db.refresh(attempt)
            await notification_service.send(
                db,
                event_type="booking_confirmed",
                shift_uid=attempt.shift_uid,
                title=f"Booking Confirmed: {attempt.booking_ref}",
                body=(
                    f"Shift {attempt.booking_ref} confirmed.\n"
                    f"Confirmation Ref: {attempt.portal_confirmation_ref}"
                ),
            )
        else:
            attempt.status = "failed"
            attempt.message = note.strip() or "User reported booking was not completed."
            db.commit()
            db.refresh(attempt)
            await notification_service.send(
                db,
                event_type="booking_failed",
                shift_uid=attempt.shift_uid,
                title=f"Booking Not Completed: {attempt.booking_ref}",
                body=f"Attempt for shift {attempt.booking_ref} failed: {attempt.message}",
            )

        return attempt

    def evaluate_auto_booking_eligibility(self, db: Session, shift: ShiftRecord) -> tuple[bool, str, str]:
        """Validate every safety gate before any automatic booking attempt could ever run."""
        if not settings.auto_booking_allowed_by_policy:
            return (
                False,
                "blocked_by_policy",
                "Automated booking is disabled because NHSP terms do not authorize booking bots.",
            )
        if not settings.auto_booking_master_switch:
            return (
                False,
                "blocked_by_policy",
                "Master switch NHSP_AUTO_BOOKING_MASTER_SWITCH is OFF.",
            )
        cfg = db.get(MonitorConfig, 1)
        if not (cfg and cfg.auto_booking_enabled):
            return False, "blocked_by_policy", "Automatic booking toggle is disabled in dashboard."

        if shift.availability_status != "available":
            return False, "duplicate_prevented", f"Shift status is '{shift.availability_status}'."

        existing = db.scalar(
            select(BookingAttempt).where(
                BookingAttempt.shift_uid == shift.shift_uid,
                BookingAttempt.status.in_(["confirmed", "pending_confirmation"]),
            )
        )
        if existing:
            return False, "duplicate_prevented", "A booking attempt already exists for this shift."

        prefs = db.get(PreferenceProfile, 1)
        if prefs:
            candidate = ShiftCandidate(
                shift_uid=shift.shift_uid,
                booking_ref=shift.booking_ref,
                shift_date=shift.shift_date,
                start_time=shift.start_time,
                end_time=shift.end_time,
                duration_hours=shift.duration_hours,
                location_name=shift.location_name,
                ward_name=shift.ward_name,
                trust_name=shift.trust_name,
                shift_type=shift.shift_type,
                hourly_pay=shift.hourly_pay,
                gross_pay=shift.gross_pay,
                overlaps_existing=shift.overlaps_existing,
                is_early_adopter=shift.is_early_adopter,
            )
            result = evaluate_shift(candidate, prefs)
            if result.hard_blocked or not result.is_match:
                return (
                    False,
                    "blocked_by_policy",
                    "Shift failed mandatory preference/exclusion verification.",
                )

        booked = db.scalars(
            select(ShiftRecord).where(ShiftRecord.availability_status == "booked")
        ).all()
        for other in booked:
            if shifts_overlap(
                shift.shift_date,
                shift.start_time,
                shift.end_time,
                other.shift_date,
                other.start_time,
                other.end_time,
            ):
                return (
                    False,
                    "overlap_blocked",
                    f"Overlaps already booked shift {other.booking_ref}.",
                )

        return True, "eligible", "All automatic booking safety gates passed."

    async def attempt_automatic_booking(self, db: Session, shift: ShiftRecord) -> BookingAttempt:
        """Record policy-blocked status (never performs unauthorized NHSP auto-booking)."""
        eligible, status_code, reason = self.evaluate_auto_booking_eligibility(db, shift)
        if not eligible:
            attempt = BookingAttempt(
                shift_uid=shift.shift_uid,
                booking_ref=shift.booking_ref,
                mode="automatic",
                status=status_code,
                message=reason,
            )
            db.add(attempt)
            db.commit()
            db.refresh(attempt)
            return attempt

        # Even if explicitly permitted in a future authorized environment, never report
        # success without a verified portal confirmation response.
        attempt = BookingAttempt(
            shift_uid=shift.shift_uid,
            booking_ref=shift.booking_ref,
            mode="automatic",
            status="pending_confirmation",
            message="Portal confirmation verification adapter is required for authorized auto-booking.",
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)
        return attempt


booking_service = BookingService()
