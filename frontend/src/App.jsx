import { useCallback, useEffect, useState } from 'react'
import {
  Bell,
  CalendarCheck,
  CheckCircle2,
  ClipboardCheck,
  LayoutDashboard,
  Pause,
  Play,
  RefreshCw,
  Settings2,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react'
import { api } from './api'
import PreferencesPanel from './components/PreferencesPanel'
import ShiftsTable from './components/ShiftsTable'
import { BookingsPanel, PortalAndAlertsPanel } from './components/PortalAndBookingsPanels'

const TABS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'shifts', label: 'Shifts', icon: CalendarCheck },
  { id: 'preferences', label: 'Preferences', icon: SlidersHorizontal },
  { id: 'bookings', label: 'Bookings', icon: ClipboardCheck },
  { id: 'portal', label: 'Portal & Alerts', icon: Settings2 },
]

function StatCard({ label, value, sub, accent = 'text-slate-900' }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${accent}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500">{sub}</div>}
    </div>
  )
}

export default function App() {
  const [tab, setTab] = useState('dashboard')
  const [dashboard, setDashboard] = useState(null)
  const [prefs, setPrefs] = useState(null)
  const [shifts, setShifts] = useState([])
  const [shiftFilter, setShiftFilter] = useState('available')
  const [matchesOnly, setMatchesOnly] = useState(false)
  const [bookings, setBookings] = useState([])
  const [logs, setLogs] = useState([])
  const [notifications, setNotifications] = useState([])
  const [toast, setToast] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const [checking, setChecking] = useState(false)
  const [handoff, setHandoff] = useState(null)

  const notify = (message, tone = 'success') => {
    setToast({ message, tone })
    setTimeout(() => setToast(null), 5000)
  }

  const refreshAll = useCallback(async () => {
    try {
      const [d, p, s, b, l, n] = await Promise.all([
        api.getDashboard(),
        api.getPreferences(),
        api.getShifts(shiftFilter, matchesOnly),
        api.getBookings(),
        api.getMonitorLogs(80),
        api.getNotifications(50),
      ])
      setDashboard(d)
      setPrefs(p)
      setShifts(s)
      setBookings(b)
      setLogs(l)
      setNotifications(n)
      setLoadError(null)
    } catch (err) {
      setLoadError(err.message)
      notify(`API error: ${err.message}`, 'error')
    } finally {
      setLoading(false)
    }
  }, [shiftFilter, matchesOnly])

  useEffect(() => {
    refreshAll()
    const timer = setInterval(refreshAll, 15000)
    return () => clearInterval(timer)
  }, [refreshAll])

  const handleToggleMonitor = async () => {
    try {
      if (dashboard?.is_running) {
        await api.stopMonitor()
        notify('Monitoring paused.')
      } else {
        await api.startMonitor()
        notify('Monitoring started.')
      }
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleCheckNow = async () => {
    setChecking(true)
    try {
      const res = await api.checkNow()
      if (res.ok) {
        notify(
          `Checked portal: ${res.available_count} available, ${res.matching_count} matching, ${res.new_count} new.`,
        )
      } else {
        notify(res.error || 'Check failed.', 'error')
      }
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setChecking(false)
    }
  }

  const handleSavePrefs = async (newPrefs) => {
    try {
      const saved = await api.savePreferences(newPrefs)
      setPrefs(saved)
      notify('Preferences saved and shifts re-evaluated.')
      await refreshAll()
    } catch (err) {
      notify(`Validation error: ${err.message}`, 'error')
    }
  }

  const handleBookAssisted = async (shift) => {
    try {
      const res = await api.startAssistedBooking(shift.shift_uid)
      setHandoff({ ...res, shift })
      notify('Assisted booking handoff created. Confirm in the official NHSP portal.')
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleConfirmBooking = async (attemptId, payload) => {
    try {
      await api.confirmBooking(attemptId, payload)
      notify(payload.confirmed ? 'Booking marked confirmed.' : 'Booking marked failed.')
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handlePortalLogin = async () => {
    try {
      notify('Opening Chromium for manual NHSP login...', 'info')
      const res = await api.portalLogin()
      notify(res.message, res.connected ? 'success' : 'error')
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleCheckSession = async () => {
    try {
      const res = await api.getPortalStatus()
      notify(res.message, res.connected ? 'success' : 'error')
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handlePortalLogout = async () => {
    try {
      const res = await api.portalLogout()
      notify(res.message)
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleUpdateConfig = async (cfg) => {
    try {
      await api.updateMonitorConfig(cfg)
      notify('Monitoring & alert settings saved.')
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleTestNotification = async () => {
    try {
      const res = await api.sendTestNotification()
      const tgStatus = res.telegram?.status || 'skipped'
      const tgErr = res.telegram?.error ? ` (${res.telegram.error})` : ''
      notify(
        `Test sent (dashboard: ${res.dashboard}, telegram: ${tgStatus}${tgErr}).`,
        tgStatus === 'failed' ? 'error' : 'success',
      )
      await refreshAll()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleVerifyTelegram = async () => {
    try {
      const res = await api.verifyTelegram()
      if (res.ok) {
        notify(
          `Telegram bot @${res.bot_username} verified! Chat ID ${
            res.chat_id_configured ? 'configured' : 'missing'
          }.`,
        )
      } else {
        notify(res.error || 'Verification failed.', 'error')
      }
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  const handleDetectChatId = async () => {
    try {
      const res = await api.detectTelegramChatId()
      if (res.ok) {
        notify(`Detected Chat ID ${res.chat_id} (${res.first_name || res.username}) and enabled Telegram!`)
        await refreshAll()
        return res.chat_id
      }
      notify(res.error || 'Could not detect Chat ID.', 'error')
      return null
    } catch (err) {
      notify(err.message, 'error')
      return null
    }
  }

  if (loading && !dashboard) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-600 text-sm">
        Loading NHSP My:Bank Shift Assistant...
      </div>
    )
  }

  if (!dashboard && loadError) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
        <div className="max-w-lg w-full rounded-2xl border border-amber-200 bg-white p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-nhsp-600 text-white font-bold">
              N
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900">
                NHSP My:Bank Shift Assistant
              </h1>
              <p className="text-xs text-amber-700 font-medium">Backend connection required</p>
            </div>
          </div>
          <p className="text-sm text-slate-700 leading-relaxed">{loadError}</p>
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600 space-y-1.5">
            <p className="font-semibold text-slate-800">How to connect on Vercel:</p>
            <ol className="list-decimal list-inside space-y-1">
              <li>Deploy the Python backend (Docker / Render via <code>render.yaml</code> / VPS).</li>
              <li>In Vercel → Project Settings → Environment Variables, set <code>VITE_API_BASE_URL</code> to your backend URL.</li>
              <li>Set <code>NHSP_CORS_ORIGINS</code> on the backend to your Vercel URL, plus your Telegram bot token and chat ID.</li>
              <li>Redeploy the Vercel frontend.</li>
            </ol>
          </div>
          <button
            type="button"
            onClick={() => {
              setLoading(true)
              refreshAll()
            }}
            className="inline-flex items-center gap-2 rounded-lg bg-nhsp-600 px-4 py-2 text-sm font-semibold text-white hover:bg-nhsp-700"
          >
            <RefreshCw className="h-4 w-4" /> Retry Connection
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="flex items-center gap-3">
              <div className="grid h-9 w-9 place-items-center rounded-xl bg-nhsp-600 text-white font-bold shadow-sm">
                N
              </div>
              <div>
                <h1 className="text-base font-bold text-slate-900 leading-tight">
                  NHSP My:Bank Shift Assistant
                </h1>
                <p className="text-xs text-slate-500">
                  {dashboard?.use_mock_portal
                    ? 'Offline Simulation Mode (Mock Portal)'
                    : 'Live NHSP Portal · Assisted Booking Mode'}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                  dashboard?.is_running
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-slate-100 text-slate-700'
                }`}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    dashboard?.is_running ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'
                  }`}
                />
                {dashboard?.monitoring_status}
              </span>

              <button
                type="button"
                onClick={handleCheckNow}
                disabled={checking}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${checking ? 'animate-spin' : ''}`} />
                {checking ? 'Checking...' : 'Check Now'}
              </button>

              <button
                type="button"
                onClick={handleToggleMonitor}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm ${
                  dashboard?.is_running
                    ? 'bg-amber-600 hover:bg-amber-700'
                    : 'bg-nhsp-600 hover:bg-nhsp-700'
                }`}
              >
                {dashboard?.is_running ? (
                  <>
                    <Pause className="h-3.5 w-3.5" /> Stop Monitoring
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" /> Start Monitoring
                  </>
                )}
              </button>
            </div>
          </div>

          <nav className="flex gap-1 overflow-x-auto pb-2">
            {TABS.map((t) => {
              const Icon = t.icon
              const active = tab === t.id
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    active
                      ? 'bg-nhsp-50 text-nhsp-700'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {t.label}
                </button>
              )
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 space-y-6">
        {toast && (
          <div
            className={`rounded-xl border px-4 py-3 text-sm font-medium shadow-sm ${
              toast.tone === 'error'
                ? 'border-rose-200 bg-rose-50 text-rose-800'
                : toast.tone === 'info'
                ? 'border-blue-200 bg-blue-50 text-blue-800'
                : 'border-emerald-200 bg-emerald-50 text-emerald-800'
            }`}
          >
            {toast.message}
          </div>
        )}

        {handoff && (
          <div className="rounded-xl border border-nhsp-500/30 bg-nhsp-50 p-4 shadow-sm flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="font-semibold text-nhsp-900 inline-flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-nhsp-600" />
                Assisted Booking Ready for {handoff.shift.booking_ref}
              </div>
              <p className="mt-1 text-sm text-nhsp-900/80">{handoff.message}</p>
            </div>
            <div className="flex items-center gap-2">
              <a
                href={handoff.handoff_url}
                target="_blank"
                rel="noreferrer"
                className="rounded-lg bg-nhsp-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-nhsp-700"
              >
                Open Official NHSP Portal
              </a>
              <button
                type="button"
                onClick={() => {
                  setHandoff(null)
                  setTab('bookings')
                }}
                className="rounded-lg border border-nhsp-600/30 bg-white px-3 py-2 text-xs font-semibold text-nhsp-700"
              >
                Go to Confirmations
              </button>
            </div>
          </div>
        )}

        {tab === 'dashboard' && dashboard && (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard
                label="Portal Connection"
                value={dashboard.portal_connected ? 'Connected' : 'Disconnected'}
                sub={
                  dashboard.last_success_at
                    ? `Last check: ${new Date(dashboard.last_success_at).toLocaleTimeString()}`
                    : 'No successful check yet'
                }
                accent={dashboard.portal_connected ? 'text-emerald-700' : 'text-amber-700'}
              />
              <StatCard
                label="Available Shifts"
                value={dashboard.available_shifts_count}
                sub={`Polling every ${dashboard.poll_interval_seconds}s`}
              />
              <StatCard
                label="Matching Shifts"
                value={dashboard.matching_shifts_count}
                sub="Based on saved preferences"
                accent="text-nhsp-600"
              />
              <StatCard
                label="Booked Shifts"
                value={dashboard.booked_shifts_count}
                sub={`${dashboard.notifications_count} alerts recorded`}
                accent="text-emerald-700"
              />
            </div>

            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">Recently Detected Shifts</h2>
                <button
                  type="button"
                  onClick={() => setTab('shifts')}
                  className="text-xs font-semibold text-nhsp-600 hover:underline"
                >
                  View all shifts →
                </button>
              </div>
              <ShiftsTable
                shifts={dashboard.recent_shifts.slice(0, 8)}
                onBookAssisted={handleBookAssisted}
                emptyText="No shifts detected yet. Click 'Check Now' or start monitoring."
              />
            </section>

            <div className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-semibold text-slate-900 mb-3 inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Successfully Booked Shifts
                </h3>
                {dashboard.booked_shifts.length === 0 ? (
                  <p className="text-sm text-slate-500">No confirmed bookings recorded yet.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {dashboard.booked_shifts.map((s) => (
                      <div key={s.shift_uid} className="py-2.5 text-sm">
                        <div className="font-medium text-slate-900">
                          {s.shift_date} · {s.start_time}–{s.end_time}
                        </div>
                        <div className="text-xs text-slate-500">
                          {s.location_name} {s.ward_name ? `· ${s.ward_name}` : ''} (Ref: {s.booking_ref})
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-semibold text-slate-900 mb-3 inline-flex items-center gap-2">
                  <Bell className="h-4 w-4 text-nhsp-600" /> Recent Notifications
                </h3>
                {dashboard.recent_notifications.length === 0 ? (
                  <p className="text-sm text-slate-500">No notifications yet.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {dashboard.recent_notifications.slice(0, 6).map((n) => (
                      <div key={n.id} className="py-2 text-sm">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-slate-900">{n.title}</span>
                          <span className="text-[11px] text-slate-400">
                            {new Date(n.created_at).toLocaleTimeString()}
                          </span>
                        </div>
                        <div className="text-xs text-slate-500 truncate">{n.body}</div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          </div>
        )}

        {tab === 'shifts' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                {['available', 'booked', 'unavailable', 'all'].map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setShiftFilter(st)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize ${
                      shiftFilter === st
                        ? 'bg-nhsp-600 text-white'
                        : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>
              <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={matchesOnly}
                  onChange={(e) => setMatchesOnly(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-nhsp-600"
                />
                Matching shifts only
              </label>
            </div>
            <ShiftsTable
              shifts={shifts}
              onBookAssisted={handleBookAssisted}
              showReasons
              emptyText="No shifts match the selected view."
            />
          </div>
        )}

        {tab === 'preferences' && prefs && (
          <PreferencesPanel
            initialPrefs={prefs}
            knownLocations={dashboard?.known_locations || []}
            knownWards={dashboard?.known_wards || []}
            onSave={handleSavePrefs}
          />
        )}

        {tab === 'bookings' && dashboard && (
          <BookingsPanel
            dashboard={dashboard}
            bookings={bookings}
            onConfirmBooking={handleConfirmBooking}
          />
        )}

        {tab === 'portal' && dashboard && (
          <PortalAndAlertsPanel
            dashboard={dashboard}
            logs={logs}
            notifications={notifications}
            onPortalLogin={handlePortalLogin}
            onPortalLogout={handlePortalLogout}
            onCheckSession={handleCheckSession}
            onUpdateConfig={handleUpdateConfig}
            onTestNotification={handleTestNotification}
            onVerifyTelegram={handleVerifyTelegram}
            onDetectChatId={handleDetectChatId}
          />
        )}
      </main>
    </div>
  )
}
