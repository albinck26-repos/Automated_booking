#!/usr/bin/env python3
"""Helper script to sign in to NHSP My:Bank locally and persist Playwright session files.

Use this when deploying the backend to a headless cloud host (e.g. Render, Railway, VPS)
that cannot open a visible browser window directly.

Usage:
    cd backend
    .venv/bin/python login_and_save_session.py
Then copy data/storage_state.json and data/session_storage.json to the server's /data volume.
"""

from __future__ import annotations

import asyncio

from app.portal.nhsp_portal import NHSPPortalClient


async def main() -> None:
    client = NHSPPortalClient()
    print("Opening Chromium to https://bank.nhsp.uk/mybank/login ...")
    print("Please sign in manually. The window will close automatically once My:Bank loads.")
    status = await client.start_manual_login(timeout_seconds=300)
    print(f"Status: {status.status} | Connected: {status.connected}")
    print(status.message)
    if status.connected:
        print(f"Saved: {client.storage_state_path}")
        print(f"Saved: {client.session_storage_path}")


if __name__ == "__main__":
    asyncio.run(main())
