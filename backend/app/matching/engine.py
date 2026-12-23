"""Independent shift matching engine supporting Strict, Flexible, and Priority modes."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

PRESET_WINDOWS: dict[str, tuple[int, int]] = {
    "morning": (6 * 60, 10 * 60 + 59),
    "afternoon": (11 * 60, 17 * 60 + 59),
    "night": (18 * 60, 5 * 60 + 59),
}


def time_to_minutes(hhmm: str) -> int:
    """Convert HH:MM string to minutes since midnight."""
    parts = hhmm.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def minute_in_window(value: int, start: int, end: int) -> bool:
    """Check if minute-of-day falls within [start, end], supporting overnight wrap."""
    if start <= end:
        return start <= value <= end
    return value >= start or value <= end


def compute_duration_hours(start_hhmm: str, end_hhmm: str) -> float:
    """Compute shift duration in hours, handling overnight shifts."""
    s = time_to_minutes(start_hhmm)
    e = time_to_minutes(end_hhmm)
    if e <= s:
        e += 24 * 60
    return round((e - s) / 60.0, 2)


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def _matches_any_term(value: str, terms: list[str]) -> bool:
    val = _norm(value)
    return any(_norm(t) in val or val in _norm(t) for t in terms if _norm(t))


@dataclass
class ShiftCandidate:
    """Normalized shift representation passed into the matching engine."""

    shift_uid: str
    booking_ref: str
    shift_date: str  # YYYY-MM-DD
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    duration_hours: float
    location_name: str
    ward_name: str = ""
    trust_name: str = ""
    shift_type: str = "Standard"
    hourly_pay: float | None = None
    gross_pay: float | None = None
    overlaps_existing: bool = False
    is_early_adopter: bool = False


@dataclass
class MatchResult:
    """Evaluation output for a single shift against saved preferences."""

    is_match: bool
    match_score: float
    priority_label: str
    hard_blocked: bool = False
    match_reasons: list[str] = field(default_factory=list)
    failed_reasons: list[str] = field(default_factory=list)
    criterion_results: dict[str, bool] = field(default_factory=dict)


def _get_attr(prefs: Any, name: str, default: Any = None) -> Any:
    if isinstance(prefs, dict):
        return prefs.get(name, default)
    return getattr(prefs, name, default)


def evaluate_shift(shift: ShiftCandidate, prefs: Any) -> MatchResult:
    """Evaluate a shift against user preferences and return match decision + score."""
    match_reasons: list[str] = []
    failed_reasons: list[str] = []
    criteria: dict[str, bool] = {}

    excluded_dates = set(_get_attr(prefs, "excluded_dates", []) or [])
    excluded_locations = _get_attr(prefs, "excluded_locations", []) or []
    excluded_wards = _get_attr(prefs, "excluded_wards", []) or []
    hide_overlapping = bool(_get_attr(prefs, "hide_overlapping", True))
    hide_early_adopter = bool(_get_attr(prefs, "hide_early_adopter_only", False))

    # --- Hard safety exclusions (always enforced in every mode) ---
    hard_blocked = False
    if shift.shift_date in excluded_dates:
        hard_blocked = True
        failed_reasons.append(f"Date {shift.shift_date} is excluded")

    if excluded_locations and _matches_any_term(shift.location_name, excluded_locations):
        hard_blocked = True
        failed_reasons.append(f"Location '{shift.location_name}' is excluded")

    if excluded_wards and shift.ward_name and _matches_any_term(shift.ward_name, excluded_wards):
        hard_blocked = True
        failed_reasons.append(f"Ward '{shift.ward_name}' is excluded")

    if hide_overlapping and shift.overlaps_existing:
        hard_blocked = True
        failed_reasons.append("Shift overlaps an existing booked shift")

    if hide_early_adopter and shift.is_early_adopter:
        hard_blocked = True
        failed_reasons.append("Shift requires AllocateMe app (early adopter restriction)")

    # --- Date / Weekday ---
    try:
        dt = date.fromisoformat(shift.shift_date)
        weekday_name = dt.strftime("%A")
    except ValueError:
        weekday_name = ""

    working_days = _get_attr(prefs, "working_days", []) or []
    if working_days:
        day_ok = weekday_name in working_days
        criteria["days"] = day_ok
        if day_ok:
            match_reasons.append(f"Day {weekday_name} is preferred")
        else:
            failed_reasons.append(f"Day {weekday_name} is not in preferred days")
    else:
        criteria["days"] = True

    specific_dates = set(_get_attr(prefs, "specific_dates", []) or [])
    range_start = _get_attr(prefs, "date_range_start", None)
    range_end = _get_attr(prefs, "date_range_end", None)
    if specific_dates or range_start or range_end:
        in_specific = shift.shift_date in specific_dates
        in_range = False
        if range_start or range_end:
            ge_start = (not range_start) or (shift.shift_date >= range_start)
            le_end = (not range_end) or (shift.shift_date <= range_end)
            in_range = ge_start and le_end
        date_ok = in_specific or in_range
        criteria["dates"] = date_ok
        if date_ok:
            match_reasons.append(f"Date {shift.shift_date} is within preferred dates")
        else:
            failed_reasons.append(f"Date {shift.shift_date} is outside preferred dates/range")
    else:
        criteria["dates"] = True

    # --- Start time / End time / Presets / Custom ranges ---
    start_min = time_to_minutes(shift.start_time)
    end_min = time_to_minutes(shift.end_time)
    earliest = _get_attr(prefs, "earliest_start_time", None)
    latest = _get_attr(prefs, "latest_start_time", None)
    preferred_end = _get_attr(prefs, "preferred_end_time", None)
    presets = _get_attr(prefs, "shift_presets", []) or []
    custom_ranges = _get_attr(prefs, "custom_time_ranges", []) or []

    time_checks: list[bool] = []
    if earliest or latest:
        e_m = time_to_minutes(earliest) if earliest else 0
        l_m = time_to_minutes(latest) if latest else 23 * 60 + 59
        ok_window = minute_in_window(start_min, e_m, l_m)
        time_checks.append(ok_window)
        if ok_window:
            match_reasons.append(
                f"Start {shift.start_time} within {earliest or '00:00'}–{latest or '23:59'}"
            )
        else:
            failed_reasons.append(
                f"Start {shift.start_time} outside {earliest or '00:00'}–{latest or '23:59'}"
            )

    if preferred_end:
        p_end_m = time_to_minutes(preferred_end)
        # Allow a 60-minute buffer around preferred end time
        diff = abs(end_min - p_end_m)
        diff = min(diff, 24 * 60 - diff)
        ok_end = diff <= 60
        time_checks.append(ok_end)
        if ok_end:
            match_reasons.append(f"End {shift.end_time} is near preferred end {preferred_end}")
        else:
            failed_reasons.append(f"End {shift.end_time} differs from preferred {preferred_end}")

    active_windows: list[tuple[int, int, str]] = []
    for preset in presets:
        if preset in PRESET_WINDOWS:
            ps, pe = PRESET_WINDOWS[preset]
            active_windows.append((ps, pe, preset))
    if "custom" in presets or custom_ranges:
        for rng in custom_ranges:
            r_start = rng.get("start") if isinstance(rng, dict) else getattr(rng, "start", None)
            r_end = rng.get("end") if isinstance(rng, dict) else getattr(rng, "end", None)
            if r_start and r_end:
                active_windows.append(
                    (time_to_minutes(r_start), time_to_minutes(r_end), f"{r_start}-{r_end}")
                )

    if active_windows:
        matched_window = next(
            (label for ws, we, label in active_windows if minute_in_window(start_min, ws, we)),
            None,
        )
        ok_preset = matched_window is not None
        time_checks.append(ok_preset)
        if ok_preset:
            match_reasons.append(f"Matches shift preset/range: {matched_window}")
        else:
            failed_reasons.append(f"Start {shift.start_time} does not match selected shift presets")

    criteria["time"] = all(time_checks) if time_checks else True

    # --- Duration ---
    min_dur = _get_attr(prefs, "min_duration_hours", None)
    max_dur = _get_attr(prefs, "max_duration_hours", None)
    dur_ok = True
    if min_dur is not None and shift.duration_hours < float(min_dur):
        dur_ok = False
        failed_reasons.append(f"Duration {shift.duration_hours}h below min {min_dur}h")
    if max_dur is not None and shift.duration_hours > float(max_dur):
        dur_ok = False
        failed_reasons.append(f"Duration {shift.duration_hours}h above max {max_dur}h")
    criteria["duration"] = dur_ok
    if dur_ok and (min_dur is not None or max_dur is not None):
        match_reasons.append(f"Duration {shift.duration_hours}h fits range")

    # --- Location & Ward ---
    preferred_locations = _get_attr(prefs, "preferred_locations", []) or []
    if preferred_locations:
        loc_ok = _matches_any_term(shift.location_name, preferred_locations)
        criteria["location"] = loc_ok
        if loc_ok:
            match_reasons.append(f"Location '{shift.location_name}' matches preferences")
        else:
            failed_reasons.append(f"Location '{shift.location_name}' not in preferred locations")
    else:
        criteria["location"] = True

    preferred_wards = _get_attr(prefs, "preferred_wards", []) or []
    if preferred_wards:
        ward_ok = bool(shift.ward_name) and _matches_any_term(shift.ward_name, preferred_wards)
        criteria["ward"] = ward_ok
        if ward_ok:
            match_reasons.append(f"Ward '{shift.ward_name}' matches preferences")
        else:
            failed_reasons.append(f"Ward '{shift.ward_name}' not in preferred wards")
    else:
        criteria["ward"] = True

    # --- Shift type ---
    shift_types = _get_attr(prefs, "shift_types", []) or []
    if shift_types:
        st_ok = any(_norm(shift.shift_type) == _norm(t) for t in shift_types)
        criteria["shift_type"] = st_ok
        if st_ok:
            match_reasons.append(f"Shift type '{shift.shift_type}' matches preferences")
        else:
            failed_reasons.append(f"Shift type '{shift.shift_type}' not in preferred types")
    else:
        criteria["shift_type"] = True

    # --- Minimum hourly pay ---
    min_pay = _get_attr(prefs, "min_hourly_pay", None)
    if min_pay is not None and float(min_pay) > 0:
        if shift.hourly_pay is not None:
            pay_ok = shift.hourly_pay >= float(min_pay)
            criteria["pay"] = pay_ok
            if pay_ok:
                match_reasons.append(f"Hourly pay £{shift.hourly_pay:.2f} meets min £{min_pay:.2f}")
            else:
                failed_reasons.append(
                    f"Hourly pay £{shift.hourly_pay:.2f} below min £{min_pay:.2f}"
                )
        else:
            criteria["pay"] = False
            failed_reasons.append("Hourly pay not displayed by portal")
    else:
        criteria["pay"] = True

    # --- Weighted Score Calculation ---
    raw_weights = _get_attr(prefs, "priority_weights", None) or {}
    if not isinstance(raw_weights, dict):
        raw_weights = {
            "date": getattr(raw_weights, "date", 8),
            "time": getattr(raw_weights, "time", 8),
            "location": getattr(raw_weights, "location", 9),
            "pay": getattr(raw_weights, "pay", 5),
            "duration": getattr(raw_weights, "duration", 7),
        }

    group_scores = {
        "date": 1.0 if (criteria["days"] and criteria["dates"]) else (0.5 if (criteria["days"] or criteria["dates"]) else 0.0),
        "time": 1.0 if criteria["time"] else 0.0,
        "location": 1.0 if (criteria["location"] and criteria["ward"]) else (0.5 if (criteria["location"] or criteria["ward"]) else 0.0),
        "pay": 1.0 if (criteria["pay"] and criteria["shift_type"]) else (0.5 if (criteria["pay"] or criteria["shift_type"]) else 0.0),
        "duration": 1.0 if criteria["duration"] else 0.0,
    }

    total_weight = sum(max(0, int(raw_weights.get(k, 5))) for k in group_scores)
    if total_weight == 0:
        score = round(100.0 * sum(group_scores.values()) / len(group_scores), 1)
    else:
        weighted_sum = sum(max(0, int(raw_weights.get(k, 5))) * group_scores[k] for k in group_scores)
        score = round((weighted_sum / total_weight) * 100.0, 1)

    # --- Mode Decision ---
    mode = (_get_attr(prefs, "matching_mode", "flexible") or "flexible").lower()
    optional_fields = set(_get_attr(prefs, "optional_fields", []) or [])
    min_score = int(_get_attr(prefs, "min_match_score", 60) or 0)

    if hard_blocked:
        is_match = False
    elif mode == "strict":
        is_match = all(criteria.values())
    elif mode == "flexible":
        mandatory_ok = all(
            passed for key, passed in criteria.items() if key not in optional_fields
        )
        is_match = mandatory_ok and score >= min_score
    else:  # priority
        is_match = score >= min_score

    if hard_blocked or not is_match:
        priority_label = "None"
    elif score >= 85:
        priority_label = "High"
    elif score >= 70:
        priority_label = "Medium"
    else:
        priority_label = "Low"

    return MatchResult(
        is_match=is_match,
        match_score=0.0 if hard_blocked else score,
        priority_label=priority_label,
        hard_blocked=hard_blocked,
        match_reasons=match_reasons,
        failed_reasons=failed_reasons,
        criterion_results=criteria,
    )


def shifts_overlap(
    date_a: str, start_a: str, end_a: str, date_b: str, start_b: str, end_b: str
) -> bool:
    """Return True if two shifts overlap in wall-clock time (handles overnight shifts)."""
    def _bounds(d_str: str, s_str: str, e_str: str) -> tuple[int, int]:
        day_ord = date.fromisoformat(d_str).toordinal() * 1440
        s = day_ord + time_to_minutes(s_str)
        e = day_ord + time_to_minutes(e_str)
        if e <= s:
            e += 1440
        return s, e

    try:
        a_start, a_end = _bounds(date_a, start_a, end_a)
        b_start, b_end = _bounds(date_b, start_b, end_b)
    except ValueError:
        return date_a == date_b and start_a == start_b

    return a_start < b_end and b_start < a_end


def make_shift_uid(booking_ref: str, shift_date: str, start_time: str, end_time: str, location: str) -> str:
    """Create a stable unique identifier for deduplication."""
    ref = (booking_ref or "").strip()
    if ref:
        return f"nhsp:{ref}"
    key = f"{shift_date}|{start_time}|{end_time}|{_norm(location)}"
    return f"nhsp:gen:{key}"


def utc_iso_now() -> str:
    return datetime.utcnow().isoformat() + "Z"
