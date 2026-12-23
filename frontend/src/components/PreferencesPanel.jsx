import { useState } from 'react'
import { Plus, Save, X } from 'lucide-react'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const PRESETS = [
  { id: 'morning', label: 'Morning (06:00–10:59)' },
  { id: 'afternoon', label: 'Afternoon (11:00–17:59)' },
  { id: 'night', label: 'Night (18:00–05:59)' },
  { id: 'custom', label: 'Custom Ranges' },
]
const SHIFT_TYPES = ['Standard', 'On Call', 'Sleep In', 'Programmed Activity']
const OPTIONAL_OPTIONS = [
  { id: 'days', label: 'Working Days' },
  { id: 'dates', label: 'Preferred Dates' },
  { id: 'time', label: 'Start/End Time' },
  { id: 'duration', label: 'Duration' },
  { id: 'location', label: 'Location' },
  { id: 'ward', label: 'Ward' },
  { id: 'shift_type', label: 'Shift Type' },
  { id: 'pay', label: 'Hourly Pay' },
]
const PRIORITY_KEYS = [
  { id: 'date', label: 'Date' },
  { id: 'time', label: 'Time' },
  { id: 'location', label: 'Location' },
  { id: 'pay', label: 'Pay' },
  { id: 'duration', label: 'Shift Duration' },
]

function ChipEditor({ label, items, onChange, placeholder, type = 'text', suggestions = [] }) {
  const [draft, setDraft] = useState('')

  const add = (val) => {
    const clean = (val ?? draft).trim()
    if (!clean || items.includes(clean)) return
    onChange([...items, clean])
    setDraft('')
  }

  return (
    <div>
      <label className="block text-sm font-medium text-slate-700 mb-1.5">{label}</label>
      <div className="flex gap-2">
        <input
          type={type}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              add()
            }
          }}
          placeholder={placeholder}
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-nhsp-600 focus:outline-none focus:ring-1 focus:ring-nhsp-600"
        />
        <button
          type="button"
          onClick={() => add()}
          className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-200"
        >
          <Plus className="h-4 w-4" /> Add
        </button>
      </div>
      {suggestions.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {suggestions
            .filter((s) => !items.includes(s))
            .slice(0, 8)
            .map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => add(s)}
                className="rounded-full border border-dashed border-slate-300 px-2.5 py-0.5 text-xs text-slate-600 hover:border-nhsp-500 hover:text-nhsp-700"
              >
                + {s}
              </button>
            ))}
        </div>
      )}
      {items.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {items.map((item) => (
            <span
              key={item}
              className="inline-flex items-center gap-1 rounded-full bg-nhsp-50 px-2.5 py-1 text-xs font-medium text-nhsp-700"
            >
              {item}
              <button
                type="button"
                onClick={() => onChange(items.filter((x) => x !== item))}
                className="text-nhsp-500 hover:text-nhsp-900"
                aria-label={`Remove ${item}`}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function PreferencesPanel({ initialPrefs, knownLocations, knownWards, onSave }) {
  const [prefs, setPrefs] = useState(initialPrefs)
  const [saving, setSaving] = useState(false)
  const [newRange, setNewRange] = useState({ start: '07:00', end: '15:00' })

  const toggleItem = (field, value) => {
    const current = prefs[field] || []
    setPrefs({
      ...prefs,
      [field]: current.includes(value) ? current.filter((x) => x !== value) : [...current, value],
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      await onSave({
        ...prefs,
        min_duration_hours: prefs.min_duration_hours === '' ? null : Number(prefs.min_duration_hours),
        max_duration_hours: prefs.max_duration_hours === '' ? null : Number(prefs.max_duration_hours),
        min_hourly_pay:
          prefs.min_hourly_pay === '' || prefs.min_hourly_pay === null
            ? null
            : Number(prefs.min_hourly_pay),
        min_match_score: Number(prefs.min_match_score),
      })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Shift Preferences</h2>
          <p className="text-sm text-slate-500">
            Configure matching rules and priorities. Saving automatically re-scores all detected shifts.
          </p>
        </div>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 rounded-lg bg-nhsp-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-nhsp-700 disabled:opacity-60"
        >
          <Save className="h-4 w-4" />
          {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </div>

      {/* A. Working days */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">A. Working Days</h3>
        <div className="flex flex-wrap gap-2">
          {DAYS.map((day) => {
            const active = prefs.working_days.includes(day)
            return (
              <button
                key={day}
                type="button"
                onClick={() => toggleItem('working_days', day)}
                className={`rounded-lg border px-3.5 py-2 text-sm font-medium transition ${
                  active
                    ? 'border-nhsp-600 bg-nhsp-600 text-white'
                    : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {day}
              </button>
            )
          })}
        </div>
      </section>

      {/* B. Preferred dates */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">B. Preferred & Excluded Dates</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Range Start</label>
            <input
              type="date"
              value={prefs.date_range_start || ''}
              onChange={(e) => setPrefs({ ...prefs, date_range_start: e.target.value || null })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Range End</label>
            <input
              type="date"
              value={prefs.date_range_end || ''}
              onChange={(e) => setPrefs({ ...prefs, date_range_end: e.target.value || null })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <ChipEditor
            label="Specific Preferred Dates"
            type="date"
            items={prefs.specific_dates}
            onChange={(val) => setPrefs({ ...prefs, specific_dates: val })}
          />
          <ChipEditor
            label="Excluded Dates (Always Blocked)"
            type="date"
            items={prefs.excluded_dates}
            onChange={(val) => setPrefs({ ...prefs, excluded_dates: val })}
          />
        </div>
      </section>

      {/* C. Working hours */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">C. Preferred Working Hours</h3>
        <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Earliest Start</label>
            <input
              type="time"
              value={prefs.earliest_start_time || ''}
              onChange={(e) => setPrefs({ ...prefs, earliest_start_time: e.target.value || null })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Latest Start</label>
            <input
              type="time"
              value={prefs.latest_start_time || ''}
              onChange={(e) => setPrefs({ ...prefs, latest_start_time: e.target.value || null })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Preferred End</label>
            <input
              type="time"
              value={prefs.preferred_end_time || ''}
              onChange={(e) => setPrefs({ ...prefs, preferred_end_time: e.target.value || null })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Min Hours</label>
            <input
              type="number"
              step="0.5"
              min="0.5"
              max="24"
              value={prefs.min_duration_hours ?? ''}
              onChange={(e) => setPrefs({ ...prefs, min_duration_hours: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Max Hours</label>
            <input
              type="number"
              step="0.5"
              min="0.5"
              max="24"
              value={prefs.max_duration_hours ?? ''}
              onChange={(e) => setPrefs({ ...prefs, max_duration_hours: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        <div>
          <span className="block text-sm font-medium text-slate-700 mb-2">Shift Presets</span>
          <div className="flex flex-wrap gap-2">
            {PRESETS.map((p) => {
              const active = prefs.shift_presets.includes(p.id)
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => toggleItem('shift_presets', p.id)}
                  className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${
                    active
                      ? 'border-nhsp-600 bg-nhsp-50 text-nhsp-700'
                      : 'border-slate-300 text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {p.label}
                </button>
              )
            })}
          </div>
        </div>
        <div>
          <span className="block text-sm font-medium text-slate-700 mb-2">Custom Time Ranges</span>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="time"
              value={newRange.start}
              onChange={(e) => setNewRange({ ...newRange, start: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <span className="text-slate-400">to</span>
            <input
              type="time"
              value={newRange.end}
              onChange={(e) => setNewRange({ ...newRange, end: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() =>
                setPrefs({
                  ...prefs,
                  custom_time_ranges: [...(prefs.custom_time_ranges || []), { ...newRange }],
                })
              }
              className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-200"
            >
              <Plus className="h-4 w-4" /> Add Range
            </button>
          </div>
          {(prefs.custom_time_ranges || []).length > 0 && (
            <div className="mt-2 flex flex-wrap gap-2">
              {prefs.custom_time_ranges.map((r, idx) => (
                <span
                  key={`${r.start}-${r.end}-${idx}`}
                  className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700"
                >
                  {r.start} – {r.end}
                  <button
                    type="button"
                    onClick={() =>
                      setPrefs({
                        ...prefs,
                        custom_time_ranges: prefs.custom_time_ranges.filter((_, i) => i !== idx),
                      })
                    }
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* D. Location */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">D. Locations & Wards</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <ChipEditor
            label="Preferred Hospitals / Workplaces"
            items={prefs.preferred_locations}
            onChange={(val) => setPrefs({ ...prefs, preferred_locations: val })}
            placeholder="e.g. Royal General Hospital"
            suggestions={knownLocations}
          />
          <ChipEditor
            label="Excluded Hospitals / Workplaces (Always Blocked)"
            items={prefs.excluded_locations}
            onChange={(val) => setPrefs({ ...prefs, excluded_locations: val })}
            placeholder="e.g. Riverside Care Centre"
            suggestions={knownLocations}
          />
          <ChipEditor
            label="Preferred Wards (optional)"
            items={prefs.preferred_wards}
            onChange={(val) => setPrefs({ ...prefs, preferred_wards: val })}
            placeholder="e.g. Acute Medical Unit"
            suggestions={knownWards}
          />
          <ChipEditor
            label="Excluded Wards (Always Blocked)"
            items={prefs.excluded_wards}
            onChange={(val) => setPrefs({ ...prefs, excluded_wards: val })}
            placeholder="e.g. Ward Z"
            suggestions={knownWards}
          />
        </div>
      </section>

      {/* E. Other Filters */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">E. Shift Type, Pay & Portal Filters</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <span className="block text-sm font-medium text-slate-700 mb-2">
              Shift Categories (empty = any)
            </span>
            <div className="flex flex-wrap gap-2">
              {SHIFT_TYPES.map((st) => {
                const active = prefs.shift_types.includes(st)
                return (
                  <button
                    key={st}
                    type="button"
                    onClick={() => toggleItem('shift_types', st)}
                    className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${
                      active
                        ? 'border-nhsp-600 bg-nhsp-50 text-nhsp-700'
                        : 'border-slate-300 text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {st}
                  </button>
                )
              })}
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Minimum Hourly Pay (£, if displayed by portal)
            </label>
            <input
              type="number"
              step="0.5"
              min="0"
              placeholder="Optional"
              value={prefs.min_hourly_pay ?? ''}
              onChange={(e) => setPrefs({ ...prefs, min_hourly_pay: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="mt-1 text-xs text-slate-500">
              Note: NHSP My:Bank unbooked shift API does not currently return hourly pay rates.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-6 pt-1">
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={prefs.hide_overlapping}
              onChange={(e) => setPrefs({ ...prefs, hide_overlapping: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-nhsp-600"
            />
            Exclude overlapping shifts
          </label>
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={prefs.hide_early_adopter_only}
              onChange={(e) => setPrefs({ ...prefs, hide_early_adopter_only: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-nhsp-600"
            />
            Hide AllocateMe-app-only shifts
          </label>
        </div>
      </section>

      {/* F. Matching Flexibility & Priorities */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
        <h3 className="text-sm font-semibold text-slate-900">F. Matching Mode & Priorities</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            {
              id: 'strict',
              title: 'Strict',
              desc: 'Every configured requirement must match.',
            },
            {
              id: 'flexible',
              title: 'Flexible',
              desc: 'Selected fields are optional; excluded dates/locations stay blocked.',
            },
            {
              id: 'priority',
              title: 'Priority-based',
              desc: 'Rank shifts using your weights and minimum score threshold.',
            },
          ].map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setPrefs({ ...prefs, matching_mode: m.id })}
              className={`rounded-xl border p-4 text-left transition ${
                prefs.matching_mode === m.id
                  ? 'border-nhsp-600 bg-nhsp-50 ring-1 ring-nhsp-600'
                  : 'border-slate-200 hover:bg-slate-50'
              }`}
            >
              <div className="font-semibold text-slate-900">{m.title}</div>
              <p className="mt-1 text-xs text-slate-600">{m.desc}</p>
            </button>
          ))}
        </div>

        {prefs.matching_mode === 'flexible' && (
          <div>
            <span className="block text-sm font-medium text-slate-700 mb-2">
              Optional Criteria (Flexible Mode)
            </span>
            <div className="flex flex-wrap gap-2">
              {OPTIONAL_OPTIONS.map((opt) => {
                const active = prefs.optional_fields.includes(opt.id)
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => toggleItem('optional_fields', opt.id)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium ${
                      active
                        ? 'border-amber-500 bg-amber-50 text-amber-800'
                        : 'border-slate-300 text-slate-600'
                    }`}
                  >
                    {active ? 'Optional: ' : ''}
                    {opt.label}
                  </button>
                )
              })}
            </div>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {PRIORITY_KEYS.map((pk) => (
            <div key={pk.id} className="rounded-lg bg-slate-50 p-3">
              <div className="flex justify-between text-sm mb-1">
                <span className="font-medium text-slate-700">{pk.label}</span>
                <span className="font-semibold text-nhsp-700">
                  {prefs.priority_weights[pk.id] ?? 5}/10
                </span>
              </div>
              <input
                type="range"
                min="0"
                max="10"
                value={prefs.priority_weights[pk.id] ?? 5}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    priority_weights: {
                      ...prefs.priority_weights,
                      [pk.id]: Number(e.target.value),
                    },
                  })
                }
                className="w-full accent-nhsp-600"
              />
            </div>
          ))}
          <div className="rounded-lg bg-nhsp-50 p-3">
            <div className="flex justify-between text-sm mb-1">
              <span className="font-medium text-nhsp-900">Min Match Score</span>
              <span className="font-semibold text-nhsp-700">{prefs.min_match_score}%</span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              step="5"
              value={prefs.min_match_score}
              onChange={(e) => setPrefs({ ...prefs, min_match_score: Number(e.target.value) })}
              className="w-full accent-nhsp-600"
            />
          </div>
        </div>
      </section>
    </form>
  )
}
