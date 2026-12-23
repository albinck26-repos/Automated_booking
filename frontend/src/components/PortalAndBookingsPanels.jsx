import { useState } from 'react'
import {
  Activity,
  Bell,
  CheckCircle2,
  ExternalLink,
  LogIn,
  LogOut,
  Pause,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Send,
} from 'lucide-react'

export function PortalAndAlertsPanel({
  dashboard,
  logs,
  notifications,
  onPortalLogin,
  onPortalLogout,
  onCheckSession,
  onUpdateConfig,
  onTestNotification,
  onVerifyTelegram,
  onDetectChatId,
}) {
  const [pollInterval, setPollInterval] = useState(dashboard.poll_interval_seconds)
  const [lookaheadDays, setLookaheadDays] = useState(dashboard.lookahead_days)
  const [tgEnabled, setTgEnabled] = useState(dashboard.telegram_enabled)
  const [tgChatId, setTgChatId] = useState(dashboard.raw_config?.telegram_chat_id_override || '')
  const [busy, setBusy] = useState(false)

  const handleSave = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await onUpdateConfig({
        poll_interval_seconds: Number(pollInterval),
        lookahead_days: Number(lookaheadDays),
        telegram_enabled: tgEnabled,
        telegram_chat_id_override: tgChatId,
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Portal Connection Card */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex items-start justify-between">
            <div>
              <h3 className="text-base font-semibold text-slate-900">NHSP My:Bank Portal Connection</h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Authenticate manually via the official login page. No credentials are stored in code.
              </p>
            </div>
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${
                dashboard.portal_connected
                  ? 'bg-emerald-100 text-emerald-800'
                  : 'bg-amber-100 text-amber-800'
              }`}
            >
              {dashboard.portal_connected ? (
                <ShieldCheck className="h-3.5 w-3.5" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5" />
              )}
              {dashboard.use_mock_portal ? 'Mock Connected' : dashboard.auth_status.replace('_', ' ')}
            </span>
          </div>

          {dashboard.last_error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-800">
              {dashboard.last_error}
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onPortalLogin}
              className="inline-flex items-center gap-1.5 rounded-lg bg-nhsp-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-nhsp-700"
            >
              <LogIn className="h-4 w-4" />
              Connect NHSP Account
            </button>
            <button
              type="button"
              onClick={onCheckSession}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="h-4 w-4" />
              Check Session
            </button>
            <button
              type="button"
              onClick={onPortalLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3.5 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50"
            >
              <LogOut className="h-4 w-4" />
              Clear Session
            </button>
          </div>
          <a
            href={dashboard.raw_config?.portal_login_url || 'https://bank.nhsp.uk/mybank/login'}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs font-medium text-nhsp-600 hover:underline"
          >
            Open official NHSP My:Bank login page <ExternalLink className="h-3 w-3" />
          </a>
        </section>

        {/* Monitoring & Telegram Card */}
        <form
          onSubmit={handleSave}
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
        >
          <h3 className="text-base font-semibold text-slate-900">Monitoring & Telegram Alerts</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Poll Interval (seconds, min {dashboard.raw_config?.min_poll_interval_seconds || 60})
              </label>
              <input
                type="number"
                min={dashboard.raw_config?.min_poll_interval_seconds || 60}
                max="3600"
                value={pollInterval}
                onChange={(e) => setPollInterval(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Lookahead Window (days)
              </label>
              <input
                type="number"
                min="1"
                max="90"
                value={lookaheadDays}
                onChange={(e) => setLookaheadDays(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="space-y-2 border-t border-slate-100 pt-3">
            <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700">
              <input
                type="checkbox"
                checked={tgEnabled}
                onChange={(e) => setTgEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-nhsp-600"
              />
              Enable Telegram Bot Notifications
            </label>
            <input
              type="text"
              placeholder="Telegram Chat ID override (optional; token stays in .env)"
              value={tgChatId}
              onChange={(e) => setTgChatId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="text-xs text-slate-500">
              Bot status:{' '}
              {dashboard.telegram_configured ? (
                <span className="font-medium text-emerald-700">Token & Chat ID configured</span>
              ) : (
                <span className="font-medium text-amber-700">
                  Set NHSP_TELEGRAM_BOT_TOKEN and NHSP_TELEGRAM_CHAT_ID in .env
                </span>
              )}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-nhsp-600 px-4 py-2 text-sm font-semibold text-white hover:bg-nhsp-700 disabled:opacity-60"
            >
              {busy ? 'Saving...' : 'Save Settings'}
            </button>
            <button
              type="button"
              onClick={onTestNotification}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <Send className="h-4 w-4" /> Send Test Alert
            </button>
            <button
              type="button"
              onClick={onVerifyTelegram}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Verify Bot
            </button>
            <button
              type="button"
              onClick={async () => {
                const cid = await onDetectChatId()
                if (cid) {
                  setTgChatId(cid)
                  setTgEnabled(true)
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-nhsp-600/40 bg-nhsp-50 px-3 py-2 text-sm font-medium text-nhsp-700 hover:bg-nhsp-100"
            >
              Auto-Detect Chat ID
            </button>
          </div>
        </form>
      </div>

      {/* Notifications & Logs */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3 inline-flex items-center gap-2">
            <Bell className="h-4 w-4 text-nhsp-600" /> Notification History
          </h3>
          <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
            {notifications.length === 0 ? (
              <p className="text-sm text-slate-500 py-4">No notifications recorded yet.</p>
            ) : (
              notifications.map((n) => (
                <div key={n.id} className="py-2.5 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-900">{n.title}</span>
                    <span className="text-[11px] uppercase rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">
                      {n.channel} · {n.status}
                    </span>
                  </div>
                  <p className="mt-1 whitespace-pre-line text-xs text-slate-600">{n.body}</p>
                  <div className="mt-1 text-[11px] text-slate-400">
                    {new Date(n.created_at).toLocaleString()}
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3 inline-flex items-center gap-2">
            <Activity className="h-4 w-4 text-nhsp-600" /> Monitoring Logs
          </h3>
          <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 font-mono text-xs">
            {logs.length === 0 ? (
              <p className="font-sans text-sm text-slate-500 py-4">No logs yet.</p>
            ) : (
              logs.map((log) => (
                <div key={log.id} className="py-2">
                  <span
                    className={`font-semibold mr-2 ${
                      log.level === 'ERROR'
                        ? 'text-rose-600'
                        : log.level === 'WARNING'
                        ? 'text-amber-600'
                        : 'text-emerald-700'
                    }`}
                  >
                    {log.level}
                  </span>
                  <span className="text-slate-700">{log.message}</span>
                  <div className="text-[10px] text-slate-400">
                    {new Date(log.created_at).toLocaleString()}
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  )
}

export function BookingsPanel({ dashboard, bookings, onConfirmBooking }) {
  const [refs, setRefs] = useState({})

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 className="text-base font-semibold text-slate-900">Booking Mode & Safety Policy</h3>
            <p className="text-sm text-slate-600 mt-1">
              <strong>Assisted Booking (Mode A)</strong> is active by default. Automatic booking
              remains locked OFF unless NHSP explicitly permits it and both safety switches are enabled.
            </p>
          </div>
          <div className="flex flex-col gap-1.5 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 font-semibold text-emerald-800">
              <CheckCircle2 className="h-3.5 w-3.5" /> Assisted Booking: Enabled
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 font-semibold text-slate-700">
              {dashboard.auto_booking_effective ? (
                <>
                  <Play className="h-3.5 w-3.5 text-emerald-600" /> Auto-Booking: ON
                </>
              ) : (
                <>
                  <Pause className="h-3.5 w-3.5 text-amber-600" /> Auto-Booking: Disabled (Policy Lock)
                </>
              )}
            </span>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">Booking Attempts & Confirmations</h3>
        {bookings.length === 0 ? (
          <p className="text-sm text-slate-500">
            No booking attempts yet. Click “Assisted Book” on any available shift to start.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {bookings.map((b) => (
              <div key={b.id} className="py-3 flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">Ref: {b.booking_ref}</span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium uppercase text-slate-700">
                      {b.mode}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                        b.status === 'confirmed'
                          ? 'bg-emerald-100 text-emerald-800'
                          : b.status === 'pending_confirmation'
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-rose-100 text-rose-800'
                      }`}
                    >
                      {b.status.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">{b.message}</p>
                  {b.portal_confirmation_ref && (
                    <div className="mt-1 text-xs font-medium text-emerald-700">
                      Portal Confirmation: {b.portal_confirmation_ref}
                    </div>
                  )}
                  <div className="mt-0.5 text-[11px] text-slate-400">
                    {new Date(b.created_at).toLocaleString()}
                  </div>
                </div>
                {b.status === 'pending_confirmation' && (
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      placeholder="Portal confirmation #"
                      value={refs[b.id] || ''}
                      onChange={(e) => setRefs({ ...refs, [b.id]: e.target.value })}
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        onConfirmBooking(b.id, {
                          confirmed: true,
                          portal_confirmation_ref: refs[b.id] || '',
                        })
                      }
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      Mark Confirmed
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        onConfirmBooking(b.id, {
                          confirmed: false,
                          note: 'Booking not completed on portal.',
                        })
                      }
                      className="rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
                    >
                      Mark Failed
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
