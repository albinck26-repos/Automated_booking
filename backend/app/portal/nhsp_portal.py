"""Playwright integration for the official NHSP My:Bank portal.

Based on live DOM and bundle inspection of https://bank.nhsp.uk/mybank/login:
- Login page: https://bank.nhsp.uk/login (form#loginForm, #login, #password, #showloadinfo, #hidePolicy)
- App shell: Angular SPA at https://bank.nhsp.uk/mybank/home
- Session tokens: ASP.NET_SessionId / .AspNet.Cookies cookies + sessionStorage tokens
  (`id_token_session` or `token_session`) + localStorage (`StaffId`, `WorkerUserProfile`).
- Shift API: POST /mybankapi/api/Calendar and POST /mybankapi/api/AvailableShifts_AdvancedSearch
- Shift DOM fallback: .listElement.listView / .list-table rows inside ListViewModalComponent.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.portal.base import (
    PlaywrightUnavailableError,
    PortalAuthStatus,
    PortalClient,
    PortalError,
    PortalNetworkError,
    RawPortalShift,
    SessionExpiredError,
)

logger = logging.getLogger(__name__)


def _uk_today() -> date:
    """Return current date in UK timezone (NHSP My:Bank operates in Europe/London)."""
    try:
        return datetime.now(ZoneInfo("Europe/London")).date()
    except Exception:
        return date.today()

SHIFT_TYPE_MAP = {
    0: "Standard",
    1: "On Call",
    2: "Sleep In",
    4: "Programmed Activity",
    "0": "Standard",
    "1": "On Call",
    "2": "Sleep In",
    "4": "Programmed Activity",
    "Standard": "Standard",
    "On-call": "On Call",
    "Sleep-in": "Sleep In",
    "Programmed Activity": "Programmed Activity",
}


def _parse_hhmm(value: Any) -> str:
    """Extract HH:MM from ISO timestamps or HH:MM(:SS) strings."""
    if not value:
        return "00:00"
    s = str(value).strip()
    if "T" in s:
        s = s.split("T", 1)[1]
    if " " in s and ":" in s:
        parts = s.split()
        for part in parts:
            if ":" in part:
                s = part
                break
    bits = s.split(":")
    if len(bits) >= 2:
        try:
            return f"{int(bits[0]):02d}:{int(bits[1]):02d}"
        except ValueError:
            pass
    return "00:00"


def _parse_date(value: Any) -> str:
    if not value:
        return _uk_today().isoformat()
    s = str(value).strip()
    if "T" in s:
        s = s.split("T", 1)[0]
    try:
        return date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        return _uk_today().isoformat()


def map_nhsp_api_shift(raw: dict[str, Any], base_url: str) -> RawPortalShift:
    """Map a JSON shift object from NHSP AvailableShifts_AdvancedSearch into RawPortalShift."""
    trust = raw.get("Trust") or {}
    location = raw.get("Location") or {}
    ward = raw.get("Ward") or {}
    shift_date = _parse_date(raw.get("ShiftDate"))
    start_time = _parse_hhmm(raw.get("StartTime"))
    end_time = _parse_hhmm(raw.get("EndTime"))
    shift_type_raw = raw.get("ShiftType", 0)
    shift_type = SHIFT_TYPE_MAP.get(shift_type_raw, str(shift_type_raw or "Standard"))
    notes_raw = raw.get("Notes")
    if isinstance(notes_raw, list):
        notes = "; ".join(str(x) for x in notes_raw if x)
    else:
        notes = str(notes_raw or "")

    gross_pay = None
    if raw.get("BankShiftCost") is not None:
        try:
            gross_pay = float(raw["BankShiftCost"])
        except (TypeError, ValueError):
            gross_pay = None

    overlapping = bool(raw.get("OverlappingBooking"))
    return RawPortalShift(
        booking_ref=str(raw.get("BookingReferenceNumber") or "").strip(),
        assignment_code=str(raw.get("AssignmentCode") or "").strip(),
        trust_name=str(trust.get("Name") or trust.get("Id") or "").strip(),
        location_name=str(location.get("Name") or location.get("Id") or "").strip(),
        ward_name=str(ward.get("Name") or ward.get("Id") or "").strip(),
        shift_date=shift_date,
        start_time=start_time,
        end_time=end_time,
        shift_type=shift_type,
        hourly_pay=None,  # NHSP My:Bank unbooked shifts do not expose hourly rate in API
        gross_pay=gross_pay,
        is_range_request=bool(raw.get("IsRangeRequest")),
        overlaps_existing=overlapping,
        is_early_adopter=bool(raw.get("IsEarlyAdopters")),
        induction_required=bool(raw.get("InductionRequired")),
        notes=notes,
        portal_url=f"{base_url.rstrip('/')}/mybank/home?date={shift_date}",
        raw_metadata={
            "agency": raw.get("Agency"),
            "range_filled_by": raw.get("RangeFilledBy"),
            "similar_shift_refs": raw.get("SimilarShiftRefNums"),
        },
    )


class NHSPPortalClient(PortalClient):
    """Real Playwright-based client for NHSP My:Bank respecting manual auth & rate limits."""

    def __init__(self) -> None:
        self.base_url = settings.portal_base_url.rstrip("/")
        self.login_url = settings.portal_login_url
        self.storage_state_path: Path = settings.resolved_session_state_path
        self.session_storage_path: Path = (
            self.storage_state_path.parent / "session_storage.json"
        )
        self._lock = asyncio.Lock()

    def _has_saved_session(self) -> bool:
        return self.storage_state_path.exists()

    def _load_session_storage(self) -> dict[str, str]:
        if not self.session_storage_path.exists():
            return {}
        try:
            data = json.loads(self.session_storage_path.read_text(encoding="utf-8"))
            return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_secure_json(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    async def _import_playwright(self):
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise PlaywrightUnavailableError(
                "Playwright is not installed. Run: pip install playwright && playwright install chromium"
            ) from exc
        return async_playwright

    async def _launch_browser(self, playwright, headless: bool):
        try:
            return await playwright.chromium.launch(headless=headless)
        except Exception as exc:
            msg = str(exc)
            if "Executable doesn't exist" in msg or "playwright install" in msg:
                raise PlaywrightUnavailableError(
                    "Chromium browser for Playwright is not installed yet. "
                    "Run: backend/.venv/bin/playwright install chromium"
                ) from exc
            raise PortalError(f"Failed to launch Chromium: {msg}") from exc

    async def _inject_session_storage(self, context, data: dict[str, str]) -> None:
        if not data:
            return
        serialized = json.dumps(data)
        await context.add_init_script(
            f"""
            (() => {{
              if (window.location.origin.startsWith('{self.base_url}')) {{
                const items = {serialized};
                for (const [k, v] of Object.entries(items)) {{
                  if (!window.sessionStorage.getItem(k)) {{
                    window.sessionStorage.setItem(k, v);
                  }}
                }}
              }}
            }})();
            """
        )

    async def check_session(self) -> PortalAuthStatus:
        if not self._has_saved_session():
            return PortalAuthStatus(
                connected=False,
                status="login_required",
                message="No saved NHSP session found. Use 'Connect NHSP Account' to log in manually.",
            )

        async_playwright = await self._import_playwright()
        async with self._lock:
            async with async_playwright() as p:
                browser = await self._launch_browser(p, headless=settings.portal_headless)
                try:
                    context = await browser.new_context(
                        storage_state=str(self.storage_state_path)
                    )
                    await self._inject_session_storage(context, self._load_session_storage())
                    page = await context.new_page()
                    await page.goto(f"{self.base_url}/mybank/home", wait_until="domcontentloaded", timeout=30000)
                    await page.wait_for_timeout(2000)
                    current_url = page.url.lower()
                    if "/login" in current_url or "signin" in current_url or "b2c" in current_url:
                        return PortalAuthStatus(
                            connected=False,
                            status="expired",
                            message="Portal session has expired. Please sign in again.",
                        )
                    return PortalAuthStatus(
                        connected=True,
                        status="connected",
                        message="Authenticated NHSP My:Bank session is active.",
                    )
                except PlaywrightUnavailableError:
                    raise
                except Exception as exc:
                    return PortalAuthStatus(
                        connected=False,
                        status="error",
                        message=f"Could not verify NHSP session: {exc}",
                    )
                finally:
                    await browser.close()

    async def start_manual_login(self, timeout_seconds: int = 300) -> PortalAuthStatus:
        """Launch a visible Chromium window so the user can authenticate directly on NHSP."""
        async_playwright = await self._import_playwright()
        async with self._lock:
            async with async_playwright() as p:
                # Manual login always opens a visible browser window.
                browser = await self._launch_browser(p, headless=False)
                try:
                    context = await browser.new_context()
                    page = await context.new_page()
                    await page.goto(self.login_url, wait_until="domcontentloaded", timeout=30000)
                    deadline = datetime.now() + timedelta(seconds=timeout_seconds)
                    logged_in = False
                    while datetime.now() < deadline:
                        if page.is_closed():
                            break
                        url = page.url.lower()
                        if "/mybank/" in url and "/login" not in url:
                            has_token = await page.evaluate(
                                """() => Boolean(
                                    window.sessionStorage.getItem('id_token_session') ||
                                    window.sessionStorage.getItem('token_session') ||
                                    document.getElementById('calendar')
                                )"""
                            )
                            if has_token:
                                logged_in = True
                                break
                        await asyncio.sleep(1.5)

                    if not logged_in:
                        return PortalAuthStatus(
                            connected=False,
                            status="login_required",
                            message="Manual login was closed or timed out before reaching My:Bank.",
                        )

                    # Persist cookies/localStorage + sessionStorage tokens securely (0600).
                    state = await context.storage_state()
                    self._save_secure_json(self.storage_state_path, state)
                    ss_data = await page.evaluate(
                        """() => {
                            const out = {};
                            for (let i = 0; i < window.sessionStorage.length; i++) {
                                const k = window.sessionStorage.key(i);
                                out[k] = window.sessionStorage.getItem(k);
                            }
                            return out;
                        }"""
                    )
                    self._save_secure_json(self.session_storage_path, ss_data)
                    logger.info("NHSP manual login completed and session saved securely.")
                    return PortalAuthStatus(
                        connected=True,
                        status="connected",
                        message="Signed in to NHSP My:Bank and saved local session.",
                    )
                finally:
                    await browser.close()

    async def clear_session(self) -> None:
        for path in (self.storage_state_path, self.session_storage_path):
            if path.exists():
                path.unlink()

    async def fetch_available_shifts(self, lookahead_days: int = 30) -> list[RawPortalShift]:
        """Fetch available shifts via authenticated page session using official endpoints."""
        if not self._has_saved_session():
            raise SessionExpiredError("No saved NHSP session. Please log in first.")

        async_playwright = await self._import_playwright()
        start_d = _uk_today()
        end_d = start_d + timedelta(days=max(1, min(lookahead_days, 90)))

        async with self._lock:
            async with async_playwright() as p:
                browser = await self._launch_browser(p, headless=settings.portal_headless)
                try:
                    context = await browser.new_context(
                        storage_state=str(self.storage_state_path)
                    )
                    await self._inject_session_storage(context, self._load_session_storage())
                    page = await context.new_page()
                    try:
                        await page.goto(
                            f"{self.base_url}/mybank/home",
                            wait_until="domcontentloaded",
                            timeout=30000,
                        )
                    except Exception as exc:
                        raise PortalNetworkError(f"Portal navigation timed out: {exc}") from exc

                    await page.wait_for_timeout(2500)
                    current_url = page.url.lower()
                    if "/login" in current_url or "signin" in current_url:
                        raise SessionExpiredError("NHSP session expired (redirected to login).")

                    # Query the portal's own shift search endpoint inside the authenticated context
                    # (single gentle request, matching normal portal usage).
                    result = await page.evaluate(
                        """async ({ startDate, endDate }) => {
                            const token = window.sessionStorage.getItem('token_session')
                                || window.sessionStorage.getItem('id_token_session')
                                || '';
                            const headers = { 'Content-Type': 'application/json' };
                            if (token) {
                                headers['Authorization'] = `Bearer ${token}`;
                            }
                            const payload = {
                                StartDate: startDate,
                                EndDate: endDate,
                                AssignmentCode: null,
                                TrustCode: [],
                                LocationCode: [],
                                WardCode: [],
                                ShiftType: null,
                                MatchShiftsToMyAvailability: false,
                                HideOverlap: false,
                                IsAvailability: false,
                            };
                            const resp = await fetch('/mybankapi/api/AvailableShifts_AdvancedSearch', {
                                method: 'POST',
                                headers,
                                credentials: 'include',
                                body: JSON.stringify(payload),
                            });
                            const ct = (resp.headers.get('content-type') || '').toLowerCase();
                            const finalUrl = (resp.url || '').toLowerCase();
                            if (
                                resp.status === 401 ||
                                resp.status === 403 ||
                                (resp.redirected && (finalUrl.includes('/login') || finalUrl.includes('signin')))
                            ) {
                                return { status: resp.status, expired: true, shifts: [] };
                            }
                            if (!resp.ok) {
                                return { status: resp.status, expired: false, error: resp.statusText, shifts: [] };
                            }
                            if (!ct.includes('json')) {
                                return { status: 403, expired: true, error: 'Non-JSON response (likely login redirect)', shifts: [] };
                            }
                            const data = await resp.json();
                            const shifts = Array.isArray(data?.Shifts)
                                ? data.Shifts
                                : (Array.isArray(data?.shifts) ? data.shifts : []);
                            return { status: resp.status, expired: false, shifts };
                        }""",
                        {"startDate": start_d.isoformat(), "endDate": end_d.isoformat()},
                    )

                    if result.get("expired"):
                        raise SessionExpiredError(
                            f"NHSP API returned HTTP {result.get('status')} (session expired)."
                        )
                    if result.get("status", 200) >= 400:
                        # Fallback to DOM extraction if API payload differs.
                        logger.warning(
                            "NHSP API search returned %s; attempting DOM fallback.",
                            result.get("status"),
                        )
                        return await self._extract_shifts_from_dom(page)

                    raw_shifts = result.get("shifts") or []
                    # Refresh rolling cookies & sessionStorage tokens after successful fetch.
                    try:
                        state = await context.storage_state()
                        self._save_secure_json(self.storage_state_path, state)
                        ss_data = await page.evaluate(
                            """() => {
                                const out = {};
                                for (let i = 0; i < window.sessionStorage.length; i++) {
                                    const k = window.sessionStorage.key(i);
                                    out[k] = window.sessionStorage.getItem(k);
                                }
                                return out;
                            }"""
                        )
                        if ss_data:
                            self._save_secure_json(self.session_storage_path, ss_data)
                    except Exception:
                        pass
                    return [map_nhsp_api_shift(item, self.base_url) for item in raw_shifts]
                finally:
                    await browser.close()

    async def _extract_shifts_from_dom(self, page) -> list[RawPortalShift]:
        """Fallback parser matching observed NHSP ListShiftComponent CSS columns."""
        rows = await page.evaluate(
            """() => {
                const items = [];
                document.querySelectorAll('.listElement.listView .list-table').forEach(tbl => {
                    const ref = tbl.querySelector('.reference-column')?.textContent?.trim() || '';
                    const loc = tbl.querySelector('.location-column')?.textContent?.trim() || '';
                    const ward = tbl.querySelector('.ward-column')?.textContent?.trim() || '';
                    const code = tbl.querySelector('.code-column')?.textContent?.trim() || '';
                    const start = tbl.querySelector('.start-column')?.textContent?.trim() || '';
                    const end = tbl.querySelector('.end-column')?.textContent?.trim() || '';
                    const overlap = Boolean(tbl.querySelector('.fa-exclamation-triangle'));
                    const isRange = Boolean(tbl.querySelector('.fa-registered'));
                    if (ref || loc) {
                        items.push({ ref, loc, ward, code, start, end, overlap, isRange });
                    }
                });
                return items;
            }"""
        )
        shifts: list[RawPortalShift] = []
        today_iso = _uk_today().isoformat()
        for row in rows:
            shifts.append(
                RawPortalShift(
                    booking_ref=row["ref"],
                    assignment_code=row["code"],
                    location_name=row["loc"],
                    ward_name=row["ward"],
                    shift_date=today_iso,
                    start_time=_parse_hhmm(row["start"]),
                    end_time=_parse_hhmm(row["end"]),
                    is_range_request=bool(row["isRange"]),
                    overlaps_existing=bool(row["overlap"]),
                    portal_url=f"{self.base_url}/mybank/home",
                )
            )
        return shifts

    async def open_assisted_handoff(self, shift: RawPortalShift | dict[str, Any]) -> dict[str, Any]:
        """Return official booking portal URL for safe one-click user confirmation."""
        shift_date = (
            shift.shift_date if isinstance(shift, RawPortalShift) else shift.get("shift_date", "")
        )
        booking_ref = (
            shift.booking_ref if isinstance(shift, RawPortalShift) else shift.get("booking_ref", "")
        )
        url = (
            f"{self.base_url}/mybank/home?date={shift_date}"
            if shift_date
            else f"{self.base_url}/mybank/home"
        )
        return {
            "handoff_url": url,
            "booking_ref": booking_ref,
            "message": (
                "Assisted booking handoff ready. Open the official NHSP My:Bank portal link, "
                "review the shift details, and confirm the booking manually."
            ),
        }
