"""Offline mock NHSP portal client for safe local testing and demos."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.portal.base import PortalAuthStatus, PortalClient, RawPortalShift


class MockNHSPPortalClient(PortalClient):
    """Generates realistic NHSP-shaped shifts without contacting the live portal."""

    def __init__(self) -> None:
        self._connected = True
        self._counter = 0

    async def check_session(self) -> PortalAuthStatus:
        if self._connected:
            return PortalAuthStatus(
                connected=True,
                status="connected",
                message="Mock portal active (offline simulation mode).",
            )
        return PortalAuthStatus(
            connected=False,
            status="expired",
            message="Simulated session expiration. Click Connect to restore.",
        )

    async def start_manual_login(self, timeout_seconds: int = 300) -> PortalAuthStatus:
        self._connected = True
        return PortalAuthStatus(
            connected=True,
            status="connected",
            message="Mock NHSP session connected.",
        )

    async def clear_session(self) -> None:
        self._connected = False

    async def fetch_available_shifts(self, lookahead_days: int = 30) -> list[RawPortalShift]:
        self._counter += 1
        today = date.today()

        def next_weekday(offset: int) -> str:
            return (today + timedelta(days=offset)).isoformat()

        shifts = [
            RawPortalShift(
                booking_ref="MOCK-1001",
                assignment_code="RN05",
                trust_name="Demo University Hospitals NHS Trust",
                location_name="Royal General Hospital",
                ward_name="Acute Medical Unit",
                shift_date=next_weekday(1),
                start_time="07:30",
                end_time="16:00",
                shift_type="Standard",
                hourly_pay=24.50,
                gross_pay=208.25,
                notes="Day shift — AMU Ward",
                portal_url="https://bank.nhsp.uk/mybank/home",
            ),
            RawPortalShift(
                booking_ref="MOCK-1002",
                assignment_code="RN05",
                trust_name="Demo University Hospitals NHS Trust",
                location_name="St Mary's Community Hospital",
                ward_name="Emergency Assessment",
                shift_date=next_weekday(2),
                start_time="07:00",
                end_time="19:30",
                shift_type="Standard",
                hourly_pay=26.00,
                gross_pay=325.00,
                notes="Long day shift",
                portal_url="https://bank.nhsp.uk/mybank/home",
            ),
            RawPortalShift(
                booking_ref="MOCK-1003",
                assignment_code="RN05",
                trust_name="Demo University Hospitals NHS Trust",
                location_name="Royal General Hospital",
                ward_name="Intensive Care Unit",
                shift_date=next_weekday(3),
                start_time="19:30",
                end_time="07:30",
                shift_type="Standard",
                hourly_pay=31.00,
                gross_pay=372.00,
                notes="Night shift",
                portal_url="https://bank.nhsp.uk/mybank/home",
            ),
            RawPortalShift(
                booking_ref="MOCK-1004",
                assignment_code="HCA02",
                trust_name="Demo University Hospitals NHS Trust",
                location_name="Riverside Care Centre",
                ward_name="Rehab Ward B",
                shift_date=next_weekday(4),
                start_time="13:00",
                end_time="21:00",
                shift_type="On Call",
                hourly_pay=16.50,
                gross_pay=132.00,
                overlaps_existing=False,
                portal_url="https://bank.nhsp.uk/mybank/home",
            ),
            RawPortalShift(
                booking_ref="MOCK-1005",
                assignment_code="RN05",
                trust_name="Demo University Hospitals NHS Trust",
                location_name="Royal General Hospital",
                ward_name="Surgical Day Unit",
                shift_date=next_weekday(5),
                start_time="08:00",
                end_time="16:30",
                shift_type="Standard",
                hourly_pay=None,
                gross_pay=None,
                is_early_adopter=True,
                notes="AllocateMe early adopter example shift",
                portal_url="https://bank.nhsp.uk/mybank/home",
            ),
        ]
        # On subsequent polls add a fresh shift so new-shift detection can be tested live.
        if self._counter >= 2:
            shifts.append(
                RawPortalShift(
                    booking_ref=f"MOCK-NEW-{self._counter}",
                    assignment_code="RN05",
                    trust_name="Demo University Hospitals NHS Trust",
                    location_name="Royal General Hospital",
                    ward_name="Cardiology Ward",
                    shift_date=next_weekday(2),
                    start_time="07:30",
                    end_time="16:00",
                    shift_type="Standard",
                    hourly_pay=27.50,
                    gross_pay=233.75,
                    notes="Newly released shift detected on poll",
                    portal_url="https://bank.nhsp.uk/mybank/home",
                )
            )
        return shifts

    async def open_assisted_handoff(self, shift: RawPortalShift | dict[str, Any]) -> dict[str, Any]:
        booking_ref = (
            shift.booking_ref if isinstance(shift, RawPortalShift) else shift.get("booking_ref", "")
        )
        return {
            "handoff_url": f"https://bank.nhsp.uk/mybank/home?ref={booking_ref}",
            "booking_ref": booking_ref,
            "message": "Simulated assisted booking handoff ready for manual confirmation.",
        }
