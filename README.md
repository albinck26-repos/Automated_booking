# Automated_booking

## NHSP My:Bank Shift Assistant

This standalone FastAPI and React/Vite application is kept separate from the
Noxus Dynamics Next.js website.

## Development

From this directory, install backend dependencies and start the API:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd ..
cp .env.example .env
cd backend
uvicorn app.main:app --reload
```

In another terminal, install the frontend dependencies and start Vite:

```bash
cd frontend
npm install
npm run dev
```

The frontend is served at `http://localhost:5173` and proxies `/api` requests
to the local backend on port 8000.

## Safety

The current UI is a local status preview; it does not access the portal or make
bookings. Automated booking remains disabled by default. Only enable any
automation if the portal's rules and applicable policy explicitly authorize it.
