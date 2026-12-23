"""Comprehensive unit and integration tests for NHSP My:Bank Shift Assistant."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.session import reconfigure_database
from app.main import app
from app.matching.engine import (
    ShiftCandidate,
    compute_duration_hours,
    evaluate_shift,
    shifts_overlap,
)
from app.monitoring.service import monitoring_engine
from app.portal.mock_portal import MockNHSPPortalClient
from app.portal.nhsp_portal import map_nhsp_api_shift


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_nhsp.db"
    reconfigure_database(db_file)
    monkeypatch.setattr(settings, "auto_booking_allowed_by_policy", False)
    monkeypatch.setattr(settings, "auto_booking_master_switch", False)
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    monkeypatch.setattr(settings, "telegram_chat_id", "")
    monitoring_engine.portal = MockNHSPPortalClient()
    yield


def test_duration_and_overlap_helpers():
    assert compute_duration_hours("07:30", "16:00") == 8.5
    assert compute_duration_hours("19:30", "07:30") == 12.0
    assert shifts_overlap("2027-01-15", "07:00", "15:00", "2027-01-15", "14:00", "22:00")
    assert not shifts_overlap("2027-01-15", "07:00", "15:00", "2027-01-15", "15:00", "23:00")
    # Overnight overlap check
    assert shifts_overlap("2027-01-15", "20:00", "08:00", "2027-01-16", "07:00", "15:00")


def test_prompt_example_flexible_match():
    prefs = {
        "working_days": ["Monday", "Wednesday", "Friday"],
        "date_range_start": "2027-01-15",
        "date_range_end": "2027-02-15",
        "excluded_dates": [],
        "earliest_start_time": "07:00",
        "latest_start_time": "09:00",
        "min_duration_hours": 8.0,
        "max_duration_hours": 12.0,
        "preferred_locations": ["Hospital A", "Hospital B"],
        "excluded_locations": [],
        "matching_mode": "flexible",
        "optional_fields": ["pay", "shift_type"],
        "priority_weights": {"date": 8, "time": 8, "location": 9, "pay": 5, "duration": 7},
        "min_match_score": 60,
    }
    # 2027-01-15 is a Friday
    candidate = ShiftCandidate(
        shift_uid="nhsp:EX1",
        booking_ref="EX1",
        shift_date="2027-01-15",
        start_time="07:30",
        end_time="16:00",
        duration_hours=8.5,
        location_name="Hospital A",
    )
    res = evaluate_shift(candidate, prefs)
    assert res.is_match is True
    assert res.match_score == 100.0
    assert res.priority_label == "High"


def test_strict_mode_and_hard_exclusions():
    prefs = {
        "working_days": ["Monday"],
        "earliest_start_time": "07:00",
        "latest_start_time": "09:00",
        "preferred_locations": ["Hospital A"],
        "excluded_dates": ["2027-01-18"],
        "excluded_locations": ["Bad Hospital"],
        "min_hourly_pay": 25.0,
        "matching_mode": "strict",
        "priority_weights": {"date": 8, "time": 8, "location": 9, "pay": 5, "duration": 7},
        "min_match_score": 60,
    }
    # Excluded date must fail even in priority mode
    excluded_date_shift = ShiftCandidate(
        shift_uid="s1",
        booking_ref="S1",
        shift_date="2027-01-18",
        start_time="07:30",
        end_time="15:30",
        duration_hours=8.0,
        location_name="Hospital A",
        hourly_pay=30.0,
    )
    assert evaluate_shift(excluded_date_shift, prefs).hard_blocked is True
    assert evaluate_shift(excluded_date_shift, {**prefs, "matching_mode": "priority"}).is_match is False

    # Missing pay fails in strict mode when min_hourly_pay is set
    no_pay_shift = ShiftCandidate(
        shift_uid="s2",
        booking_ref="S2",
        shift_date="2027-01-25",
        start_time="07:30",
        end_time="15:30",
        duration_hours=8.0,
        location_name="Hospital A",
        hourly_pay=None,
    )
    assert evaluate_shift(no_pay_shift, prefs).is_match is False


def test_nhsp_api_mapper():
    raw = {
        "BookingReferenceNumber": "REF-9988",
        "AssignmentCode": "RN05",
        "Trust": {"Id": "T1", "Name": "Example NHS Trust"},
        "Location": {"Id": "L1", "Name": "City Hospital"},
        "Ward": {"Id": "W1", "Name": "Ward 4B"},
        "ShiftDate": "2027-02-01T00:00:00",
        "StartTime": "07:30:00",
        "EndTime": "16:00:00",
        "ShiftType": 0,
        "OverlappingBooking": False,
        "IsEarlyAdopters": False,
        "Notes": ["Bring ID"],
    }
    mapped = map_nhsp_api_shift(raw, "https://bank.nhsp.uk")
    assert mapped.booking_ref == "REF-9988"
    assert mapped.location_name == "City Hospital"
    assert mapped.shift_date == "2027-02-01"
    assert mapped.start_time == "07:30"
    assert mapped.end_time == "16:00"
    assert mapped.shift_type == "Standard"
    assert mapped.notes == "Bring ID"


def test_end_to_end_api_workflow():
    with TestClient(app) as client:
        # 1. Health check
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # 2. Update preferences so mock shifts match broadly
        prefs_payload = {
            "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "specific_dates": [],
            "date_range_start": date.today().isoformat(),
            "date_range_end": (date.today() + timedelta(days=14)).isoformat(),
            "excluded_dates": [],
            "earliest_start_time": "06:00",
            "latest_start_time": "22:00",
            "preferred_end_time": None,
            "min_duration_hours": 4.0,
            "max_duration_hours": 14.0,
            "shift_presets": [],
            "custom_time_ranges": [],
            "preferred_locations": ["Royal General Hospital"],
            "excluded_locations": ["Riverside Care Centre"],
            "preferred_wards": [],
            "excluded_wards": [],
            "shift_types": [],
            "min_hourly_pay": None,
            "hide_overlapping": True,
            "hide_early_adopter_only": False,
            "matching_mode": "flexible",
            "optional_fields": ["pay", "shift_type"],
            "priority_weights": {"date": 8, "time": 8, "location": 9, "pay": 5, "duration": 7},
            "min_match_score": 60,
        }
        pr = client.put("/api/preferences", json=prefs_payload)
        assert pr.status_code == 200

        # 3. Trigger poll cycle #1
        chk1 = client.post("/api/monitor/check-now")
        assert chk1.status_code == 200
        data1 = chk1.json()
        assert data1["ok"] is True
        assert data1["available_count"] == 5
        assert data1["new_count"] == 5
        assert data1["matching_count"] >= 2
        first_notified = data1["notified_count"]
        assert first_notified == data1["matching_count"]

        # 4. Trigger poll cycle #2 -> dedupe prevents duplicate alerts for same shifts,
        # only notifies newly released MOCK-NEW-2 shift
        chk2 = client.post("/api/monitor/check-now")
        assert chk2.status_code == 200
        data2 = chk2.json()
        assert data2["new_count"] == 1
        assert data2["notified_count"] == 1

        # 5. Assisted booking handoff + confirmation requires portal confirmation ref
        shifts = client.get("/api/shifts?status=available&matches_only=true").json()
        assert len(shifts) >= 1
        target_uid = shifts[0]["shift_uid"]

        # Auto-booking must be blocked by policy!
        auto_res = client.post(f"/api/bookings/auto/{target_uid}")
        assert auto_res.status_code == 200
        assert auto_res.json()["status"] == "blocked_by_policy"

        # Enabling auto-booking via config API must return 403
        bad_cfg = client.put("/api/monitor/config", json={"auto_booking_enabled": True})
        assert bad_cfg.status_code == 403

        # Assisted booking succeeds
        assist = client.post("/api/bookings/assisted", json={"shift_uid": target_uid})
        assert assist.status_code == 200
        attempt_id = assist.json()["attempt_id"]
        assert "handoff_url" in assist.json()

        # Confirming without reference fails
        fail_confirm = client.post(
            f"/api/bookings/{attempt_id}/confirm",
            json={"confirmed": True, "portal_confirmation_ref": ""},
        )
        assert fail_confirm.status_code == 400

        # Confirming with real reference marks shift booked
        ok_confirm = client.post(
            f"/api/bookings/{attempt_id}/confirm",
            json={"confirmed": True, "portal_confirmation_ref": "NHSP-CONF-12345"},
        )
        assert ok_confirm.status_code == 200
        assert ok_confirm.json()["status"] == "confirmed"

        # Dashboard reflects booked shift
        dash = client.get("/api/dashboard").json()
        assert dash["booked_shifts_count"] == 1
        assert dash["auto_booking_effective"] is False

        # Start / Stop monitoring lifecycle
        assert client.post("/api/monitor/start").json()["status"] == "running"
        assert client.post("/api/monitor/stop").json()["status"] == "paused"

        # Validation rejects invalid duration range
        bad_prefs = {**prefs_payload, "min_duration_hours": 12.0, "max_duration_hours": 6.0}
        assert client.put("/api/preferences", json=bad_prefs).status_code == 422


@pytest.mark.asyncio
async def test_telegram_retry_and_preference_rematch_alert(monkeypatch):
    from app.notifications.telegram import notification_service

    monkeypatch.setattr(settings, "telegram_enabled", True)
    monkeypatch.setattr(settings, "telegram_bot_token", "123456:fake-token-for-unit-test")
    monkeypatch.setattr(settings, "telegram_chat_id", "999888")

    # Test dashboard OFF overrides .env ON
    with TestClient(app) as client:
        client.put("/api/monitor/config", json={"telegram_enabled": False})
        res = client.post("/api/notifications/test").json()
        assert res["telegram"]["status"] == "skipped"
        assert res["delivered_all_enabled"] is True

        # Enable Telegram in dashboard, force first delivery to fail
        client.put("/api/monitor/config", json={"telegram_enabled": True})
        calls = []

        async def fail_send(bot_token, chat_id, text, action_url=None, action_label="Open Shift on NHSP"):
            calls.append({"action_url": action_url, "action_label": action_label})
            return {"status": "failed", "error": "temporary timeout"}

        monkeypatch.setattr(notification_service, "_send_telegram", fail_send)
        client.put(
            "/api/preferences",
            json={
                "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                "preferred_locations": ["Royal General Hospital"],
                "excluded_locations": ["Riverside Care Centre"],
                "earliest_start_time": "06:00",
                "latest_start_time": "22:00",
                "min_duration_hours": 4.0,
                "max_duration_hours": 14.0,
                "matching_mode": "flexible",
                "optional_fields": ["pay", "shift_type"],
                "priority_weights": {"date": 8, "time": 8, "location": 9, "pay": 5, "duration": 7},
                "min_match_score": 60,
            },
        )
        r1 = client.post("/api/monitor/check-now").json()
        assert r1["ok"] is True
        # Because Telegram failed, notified_count must stay 0 so it retries!
        assert r1["notified_count"] == 0
        assert len(calls) >= 1
        assert calls[0]["action_url"].startswith("https://bank.nhsp.uk/")

        # Restore Telegram delivery -> next poll retries unnotified shifts and marks them notified
        async def ok_send(bot_token, chat_id, text, action_url=None, action_label="Open Shift on NHSP"):
            return {"status": "sent", "attempts": 1}

        monkeypatch.setattr(notification_service, "_send_telegram", ok_send)
        r2 = client.post("/api/monitor/check-now").json()
        assert r2["notified_count"] >= 1

        # Next poll after changing preferences to include St Mary's notifies that previously skipped shift
        client.put(
            "/api/preferences",
            json={
                "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                "preferred_locations": ["Royal General Hospital", "St Mary's Community Hospital"],
                "excluded_locations": ["Riverside Care Centre"],
                "earliest_start_time": "06:00",
                "latest_start_time": "22:00",
                "min_duration_hours": 4.0,
                "max_duration_hours": 14.0,
                "matching_mode": "flexible",
                "optional_fields": ["pay", "shift_type"],
                "priority_weights": {"date": 8, "time": 8, "location": 9, "pay": 5, "duration": 7},
                "min_match_score": 60,
            },
        )
        r3 = client.post("/api/monitor/check-now").json()
        assert r3["notified_count"] >= 1

