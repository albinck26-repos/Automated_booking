"""Telegram Bot API notifier with inline buttons, retries, and persistent audit logs."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import MonitorConfig, NotificationLog

logger = logging.getLogger(__name__)


def format_match_message(shift: Any) -> tuple[str, str]:
    """Format a user-friendly notification title and body for a matching shift."""
    title = f"NEW MATCHING SHIFT: {shift.location_name}"
    pay_line = f"\nPay: £{shift.hourly_pay:.2f}/hr" if getattr(shift, "hourly_pay", None) else ""
    ward_line = f"\nWard: {shift.ward_name}" if getattr(shift, "ward_name", "") else ""
    body = (
        f"NEW MATCHING SHIFT FOUND!\n\n"
        f"Ref: {shift.booking_ref}\n"
        f"Location: {shift.location_name}{ward_line}\n"
        f"Date: {shift.shift_date}\n"
        f"Start: {shift.start_time}\n"
        f"End: {shift.end_time}\n"
        f"Duration: {shift.duration_hours} hours{pay_line}\n"
        f"Match score: {shift.match_score:.0f}% ({shift.priority_label})\n\n"
        f"Status: Available (Assisted Booking Ready)\n"
        f"Portal: {shift.portal_url}"
    )
    return title, body


class NotificationService:
    """Dispatches notifications to the local audit log and Telegram Bot API."""

    def get_telegram_state(self, db: Session) -> tuple[bool, str, str]:
        """Return (enabled, bot_token, chat_id) respecting dashboard toggle override."""
        cfg = db.get(MonitorConfig, 1)
        tg_enabled = bool(cfg.telegram_enabled) if cfg is not None else bool(settings.telegram_enabled)
        bot_token = settings.telegram_bot_token.strip()
        chat_id = ((cfg and cfg.telegram_chat_id_override) or settings.telegram_chat_id).strip()
        return tg_enabled, bot_token, chat_id

    async def send(
        self,
        db: Session,
        *,
        event_type: str,
        title: str,
        body: str,
        shift_uid: str | None = None,
        action_url: str | None = None,
        action_label: str = "Open Shift on NHSP",
    ) -> dict[str, Any]:
        # Always persist a dashboard notification record.
        dash_log = NotificationLog(
            event_type=event_type,
            shift_uid=shift_uid,
            channel="dashboard",
            status="sent",
            title=title,
            body=body,
        )
        db.add(dash_log)
        db.commit()

        tg_enabled, bot_token, chat_id = self.get_telegram_state(db)
        telegram_result: dict[str, Any] = {
            "status": "skipped",
            "reason": "disabled" if not tg_enabled else "unconfigured",
        }
        if tg_enabled and bot_token and chat_id:
            telegram_result = await self._send_telegram(
                bot_token=bot_token,
                chat_id=chat_id,
                text=body,
                action_url=action_url,
                action_label=action_label,
            )
            tg_log = NotificationLog(
                event_type=event_type,
                shift_uid=shift_uid,
                channel="telegram",
                status=telegram_result["status"],
                title=title,
                body=body,
                error_message=telegram_result.get("error"),
            )
            db.add(tg_log)
            db.commit()
        elif tg_enabled:
            logger.info("Telegram enabled but bot token or chat ID is missing; skipping external push.")

        return {
            "dashboard": "sent",
            "telegram": telegram_result,
            "delivered_all_enabled": (not tg_enabled)
            or (telegram_result["status"] == "sent"),
        }

    async def verify_telegram(self, db: Session) -> dict[str, Any]:
        """Validate Bot Token with getMe and inspect error hints cleanly (never logs token)."""
        _, bot_token, chat_id = self.get_telegram_state(db)
        if not bot_token:
            return {"ok": False, "error": "NHSP_TELEGRAM_BOT_TOKEN is not set in .env."}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                me_resp = await client.get(f"https://api.telegram.org/bot{bot_token}/getMe")
            if me_resp.status_code != 200:
                return {"ok": False, "error": "Invalid Telegram bot token (getMe rejected it)."}
            bot_info = me_resp.json().get("result", {})
            return {
                "ok": True,
                "bot_username": bot_info.get("username"),
                "chat_id_configured": bool(chat_id),
                "chat_id": chat_id or None,
            }
        except Exception as exc:
            return {"ok": False, "error": f"Could not reach Telegram API: {exc}"}

    async def detect_latest_chat_id(self) -> dict[str, Any]:
        """Fetch latest chat ID from getUpdates after the user sends /start to their bot."""
        bot_token = settings.telegram_bot_token.strip()
        if not bot_token:
            return {"ok": False, "error": "NHSP_TELEGRAM_BOT_TOKEN is not set in .env."}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"https://api.telegram.org/bot{bot_token}/getUpdates")
            if resp.status_code != 200:
                return {"ok": False, "error": f"Telegram getUpdates failed (HTTP {resp.status_code})."}
            updates = resp.json().get("result") or []
            for upd in reversed(updates):
                msg = upd.get("message") or upd.get("edited_message") or upd.get("channel_post") or {}
                chat = msg.get("chat") or {}
                if chat.get("id") is not None:
                    return {
                        "ok": True,
                        "chat_id": str(chat["id"]),
                        "first_name": chat.get("first_name") or chat.get("title") or "",
                        "username": chat.get("username") or "",
                    }
            return {
                "ok": False,
                "error": "No messages found yet. Open your bot in Telegram, tap Start (or send 'hi'), then try again.",
            }
        except Exception as exc:
            return {"ok": False, "error": f"Could not reach Telegram API: {exc}"}

    async def _send_telegram(
        self,
        bot_token: str,
        chat_id: str,
        text: str,
        action_url: str | None = None,
        action_label: str = "Open Shift on NHSP",
    ) -> dict[str, Any]:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        if action_url and action_url.startswith(("https://", "http://")):
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": action_label, "url": action_url}]]
            }

        last_error = ""
        for attempt in range(1, 4):
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    return {"status": "sent", "attempts": attempt}

                body_preview = resp.text[:250]
                if resp.status_code == 400 and "chat not found" in body_preview.lower():
                    return {
                        "status": "failed",
                        "error": "Chat not found. Message your bot in Telegram first (tap Start) and verify Chat ID.",
                    }
                if resp.status_code == 401:
                    return {
                        "status": "failed",
                        "error": "Unauthorized: check NHSP_TELEGRAM_BOT_TOKEN in .env.",
                    }
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = f"HTTP {resp.status_code}: {body_preview}"
                    if attempt < 3:
                        await asyncio.sleep(1.5 * attempt)
                        continue
                return {"status": "failed", "error": f"HTTP {resp.status_code}: {body_preview}"}
            except Exception as exc:
                last_error = str(exc)
                if attempt < 3:
                    await asyncio.sleep(1.5 * attempt)
                    continue

        logger.warning("Telegram notification failed after retries: %s", last_error)
        return {"status": "failed", "error": last_error}


notification_service = NotificationService()
