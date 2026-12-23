const API_ORIGIN = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
const BASE = `${API_ORIGIN}/api`

async function request(path, options = {}) {
  const response = await fetch(`${BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })
  const text = await response.text()
  const contentType = (response.headers.get('content-type') || '').toLowerCase()
  if (contentType.includes('text/html') || text.trimStart().startsWith('<!doctype')) {
    throw new Error(
      'Backend API is not connected on this host. Set VITE_API_BASE_URL in Vercel Environment Variables to your running FastAPI backend URL (Render/Railway/VPS) and redeploy.',
    )
  }
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { detail: text }
  }
  if (!response.ok) {
    throw new Error(data?.detail || `HTTP ${response.status}`)
  }
  return data
}

export const api = {
  getDashboard: () => request('/dashboard'),
  getPreferences: () => request('/preferences'),
  savePreferences: (prefs) =>
    request('/preferences', { method: 'PUT', body: JSON.stringify(prefs) }),
  getShifts: (status = 'available', matchesOnly = false) =>
    request(`/shifts?status=${encodeURIComponent(status)}&matches_only=${matchesOnly}`),
  startMonitor: () => request('/monitor/start', { method: 'POST' }),
  stopMonitor: () => request('/monitor/stop', { method: 'POST' }),
  checkNow: () => request('/monitor/check-now', { method: 'POST' }),
  updateMonitorConfig: (cfg) =>
    request('/monitor/config', { method: 'PUT', body: JSON.stringify(cfg) }),
  getMonitorLogs: (limit = 80) => request(`/monitor/logs?limit=${limit}`),
  getPortalStatus: () => request('/portal/status'),
  portalLogin: () => request('/portal/login', { method: 'POST' }),
  portalLogout: () => request('/portal/logout', { method: 'POST' }),
  getBookings: () => request('/bookings'),
  startAssistedBooking: (shiftUid) =>
    request('/bookings/assisted', {
      method: 'POST',
      body: JSON.stringify({ shift_uid: shiftUid, confirm_manual_review: true }),
    }),
  confirmBooking: (attemptId, payload) =>
    request(`/bookings/${attemptId}/confirm`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getNotifications: (limit = 50) => request(`/notifications?limit=${limit}`),
  sendTestNotification: () => request('/notifications/test', { method: 'POST' }),
  verifyTelegram: () => request('/notifications/telegram/verify'),
  detectTelegramChatId: () =>
    request('/notifications/telegram/detect-chat-id', { method: 'POST' }),
}
