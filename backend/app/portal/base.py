"""Abstract portal client interface and normalized exceptions/types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class PortalError(Exception):
    """Base error for portal operations."""


class SessionExpiredError(PortalError):
    """Raised when the portal redirects to login or returns 401/403."""


class PortalNetworkError(PortalError):
    """Raised on temporary timeouts or network errors."""


class PlaywrightUnavailableError(PortalError):
    """Raised when Playwright browser binaries are not installed."""


@dataclass
class RawPortalShift:
    """Normalized shift extracted from NHSP My:Bank (API or DOM)."""

    booking_ref: str
    assignment_code: str = ""
    trust_name: str = ""
    location_name: str = ""
    ward_name: str = ""
    shift_date: str = ""  # YYYY-MM-DD
    start_time: str = ""  # HH:MM
    end_time: str = ""  # HH:MM
    shift_type: str = "Standard"
    hourly_pay: float | None = None
    gross_pay: float | None = None
    is_range_request: bool = False
    overlaps_existing: bool = False
    is_early_adopter: bool = False
    induction_required: bool = False
    notes: str = ""
    portal_url: str = "https://bank.nhsp.uk/mybank/home"
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PortalAuthStatus:
    connected: bool
    status: str  # connected | login_required | expired | error
    message: str = ""


class PortalClient(ABC):
    """Interface implemented by both the real NHSP Playwright client and the offline mock client."""

    @abstractmethod
    async def check_session(self) -> PortalAuthStatus:
        """Check whether a valid authenticated session currently exists."""

    @abstractmethod
    async def start_manual_login(self, timeout_seconds: int = 300) -> PortalAuthStatus:
        """Open a visible browser window for manual login and persist session state."""

    @abstractmethod
    async def clear_session(self) -> None:
        """Remove locally persisted browser session data."""

    @abstractmethod
    async def fetch_available_shifts(self, lookahead_days: int = 30) -> list[RawPortalShift]:
        """Fetch currently available shifts from the portal."""

    @abstractmethod
    async def open_assisted_handoff(self, shift: RawPortalShift | dict[str, Any]) -> dict[str, Any]:
        """Open the official portal booking view for manual user confirmation."""
