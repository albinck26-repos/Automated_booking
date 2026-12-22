import { useEffect, useState } from 'react'

export default function App() {
  const [apiStatus, setApiStatus] = useState({ state: 'checking' })

  useEffect(() => {
    let active = true

    fetch('/api/health')
      .then((response) => {
        if (!response.ok) {
          throw new Error(`Backend returned HTTP ${response.status}`)
        }
        return response.json()
      })
      .then((data) => {
        if (active) setApiStatus({ state: 'connected', service: data.service })
      })
      .catch((error) => {
        if (active) setApiStatus({ state: 'error', message: error.message })
      })

    return () => {
      active = false
    }
  }, [])

  return (
    <main className="page-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Shift Assistant home">
          <span className="brand-mark" aria-hidden="true">S</span>
          <span>Shift Assistant</span>
        </a>
        <span className="environment">LOCAL PREVIEW</span>
      </header>

      <section className="welcome" aria-labelledby="page-title">
        <p className="eyebrow">NHSP MY:BANK</p>
        <h1 id="page-title">Shift monitoring assistant</h1>
        <p className="intro">
          Monitor your assistant connection here. Portal access and booking
          automation are not enabled in this preview.
        </p>
      </section>

      <section className="status-card" aria-labelledby="status-title">
        <div className="status-heading">
          <div>
            <p className="eyebrow">SERVICE STATUS</p>
            <h2 id="status-title">Backend connection</h2>
          </div>
          <span
            className={`status-indicator ${apiStatus.state}`}
            aria-label={`Backend ${apiStatus.state}`}
          />
        </div>
        {apiStatus.state === 'checking' && <p>Checking the local API…</p>}
        {apiStatus.state === 'connected' && (
          <p className="status-message">
            Connected to {apiStatus.service}.
          </p>
        )}
        {apiStatus.state === 'error' && (
          <p className="status-message error">
            Could not connect to the backend: {apiStatus.message}
          </p>
        )}
      </section>
      <p className="safety-note">
        Booking controls remain disabled unless separately configured and
        authorized.
      </p>
    </main>
  )
}
