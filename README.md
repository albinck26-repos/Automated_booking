# NHSP My:Bank Shift Monitoring & Telegram Alert Assistant

Monitors available shifts on **NHSP My:Bank** (`https://bank.nhsp.uk/mybank/login`), matches shifts against your saved preferences, and sends instant **Telegram alerts** with a one-tap **Open Shift on NHSP** button for fast Assisted Booking.

## Policy & Safety Notice

- NHSP My:Bank terms do not authorize automated booking bots or scripts.
- **Assisted Booking (Mode A)** is active: instant Telegram alert + direct link (`?date=YYYY-MM-DD`) so you review and confirm on the official portal in seconds without account risk.
- **Automatic Booking (Mode B)** stays strictly locked OFF unless both `NHSP_AUTO_BOOKING_ALLOWED_BY_POLICY=true` and `NHSP_AUTO_BOOKING_MASTER_SWITCH=true` are set.

---

## Architecture

- **Frontend (`frontend/`)**: React 18, Vite, Tailwind CSS — deployable on **Vercel** (`frontend/vercel.json`)
- **Backend (`backend/`)**: Python 3.12, FastAPI, SQLAlchemy (SQLite WAL), APScheduler, Playwright Chromium, httpx (Telegram Bot API with inline buttons & retries)

> **Important about Vercel:** Vercel is serverless (no persistent background loop, no SQLite disk, no Playwright Chromium). Deploy the **React dashboard to Vercel** and the **Python backend to a persistent container host** (Render via `render.yaml`, Railway, Fly.io, or a VPS via Docker Compose).

---

## 1. Set Up Telegram Alerts (1 Minute)

1. Open Telegram and message **`@BotFather`** → `/newbot` → copy the **Bot Token**.
2. Search for your new bot in Telegram and tap **Start** (send `hi`).
3. Put the token in `.env`:
   ```env
   NHSP_TELEGRAM_ENABLED=true
   NHSP_TELEGRAM_BOT_TOKEN=123456:ABC...
   NHSP_TELEGRAM_CHAT_ID=
   ```
4. Open the dashboard → **Portal & Alerts** → click **Auto-Detect Chat ID** → click **Verify Bot** → click **Send Test Alert**.
   - Failed Telegram sends automatically retry (up to 3x per push, plus re-queued on the next poll without marking the shift notified).
   - Every matching-shift alert includes a clickable **`Open Shift on NHSP`** inline button.

---

## 2. Run Locally (All-in-One)

```bash
cp .env.example .env
# Optional: edit .env to add Telegram token and set NHSP_USE_MOCK_PORTAL=false (or true to demo)
backend/.venv/bin/playwright install chromium
./start.sh
```

Open **http://127.0.0.1:8000**.

1. Go to **Portal & Alerts** → **Connect NHSP Account** → log in manually in the visible Chromium window. Session tokens are saved locally (`data/storage_state.json`, `data/session_storage.json`, mode `0600`).
2. Configure **Preferences** (working days, date range, excluded dates, start/end hours, duration, locations, matching mode).
3. Click **Start Monitoring**.

---

## 3. Deploy to Production (Vercel Frontend + Render/VPS Backend)

### Step A — Deploy the Backend (Always-On)
**Option 1: Render (`render.yaml`)**
1. Push this repo to GitHub.
2. Create a **Blueprint** in Render pointing to the repo (`render.yaml` configures Docker + persistent `/data` disk).
3. Set secrets in Render:
   - `NHSP_TELEGRAM_BOT_TOKEN`
   - `NHSP_TELEGRAM_CHAT_ID`
   - `NHSP_CORS_ORIGINS=https://your-app.vercel.app`
4. Copy your backend URL (e.g. `https://nhsp-shift-assistant.onrender.com`).

**Option 2: VPS with Docker Compose**
```bash
cp .env.example .env
docker compose up -d --build
```

### Step B — Save Your NHSP Session for the Headless Server
Because cloud servers have no screen, log in once from your laptop:
```bash
cd backend
.venv/bin/python login_and_save_session.py
```
Upload the generated `backend/data/storage_state.json` and `backend/data/session_storage.json` to `/data/` on your backend host (mode `0600`). Rolling cookies and tokens auto-refresh after every successful poll.

### Step C — Deploy the Frontend to Vercel
1. Import the repo in **Vercel**.
2. Set **Root Directory** to `frontend`.
3. Add environment variable:
   ```
   VITE_API_BASE_URL=https://nhsp-shift-assistant.onrender.com
   ```
4. Deploy! (`frontend/vercel.json` handles SPA routing automatically.)

> **Security note:** If you expose the backend on a public URL, put it behind HTTPS and consider placing it behind a reverse-proxy auth layer (e.g. Cloudflare Access / Basic Auth / VPN) since the API does not add separate user accounts on top of your single-user local NHSP session.

---

## Running Tests

```bash
cd backend
.venv/bin/pytest -v
```
