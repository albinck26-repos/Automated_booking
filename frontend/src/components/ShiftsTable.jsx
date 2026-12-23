import { AlertTriangle, CheckCircle2, Clock, ExternalLink, MapPin } from 'lucide-react'

function scoreBadgeClass(score, isMatch) {
  if (!isMatch) return 'bg-slate-100 text-slate-600'
  if (score >= 85) return 'bg-emerald-100 text-emerald-800'
  if (score >= 70) return 'bg-blue-100 text-blue-800'
  return 'bg-amber-100 text-amber-800'
}

export default function ShiftsTable({ shifts, onBookAssisted, showReasons = false, emptyText = 'No shifts found.' }) {
  if (!shifts || shifts.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
        {emptyText}
      </div>
    )
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="min-w-full divide-y divide-slate-200 text-sm">
        <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-4 py-3">Date & Time</th>
            <th className="px-4 py-3">Location / Ward</th>
            <th className="px-4 py-3">Type / Pay</th>
            <th className="px-4 py-3">Match</th>
            <th className="px-4 py-3">Status</th>
            <th className="px-4 py-3 text-right">Action</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {shifts.map((shift) => (
            <tr key={shift.shift_uid} className="hover:bg-slate-50/70">
              <td className="px-4 py-3 align-top">
                <div className="font-semibold text-slate-900">{shift.shift_date}</div>
                <div className="mt-0.5 inline-flex items-center gap-1 text-xs text-slate-600">
                  <Clock className="h-3.5 w-3.5 text-slate-400" />
                  {shift.start_time}–{shift.end_time} ({shift.duration_hours}h)
                </div>
                <div className="mt-0.5 text-xs text-slate-400">Ref: {shift.booking_ref}</div>
              </td>
              <td className="px-4 py-3 align-top">
                <div className="inline-flex items-center gap-1 font-medium text-slate-900">
                  <MapPin className="h-3.5 w-3.5 text-nhsp-600" />
                  {shift.location_name || 'Unknown'}
                </div>
                {shift.ward_name && <div className="text-xs text-slate-500">{shift.ward_name}</div>}
                {shift.assignment_code && (
                  <div className="text-xs text-slate-400">Code: {shift.assignment_code}</div>
                )}
              </td>
              <td className="px-4 py-3 align-top">
                <div className="text-slate-800">{shift.shift_type}</div>
                <div className="text-xs text-slate-500">
                  {shift.hourly_pay ? `£${shift.hourly_pay.toFixed(2)}/hr` : 'Pay N/A'}
                  {shift.gross_pay ? ` (£${shift.gross_pay.toFixed(2)})` : ''}
                </div>
                {shift.overlaps_existing && (
                  <span className="mt-1 inline-flex items-center gap-1 rounded bg-red-50 px-1.5 py-0.5 text-[11px] font-medium text-red-700">
                    <AlertTriangle className="h-3 w-3" /> Overlap
                  </span>
                )}
                {shift.is_early_adopter && (
                  <span className="mt-1 inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                    AllocateMe Only
                  </span>
                )}
              </td>
              <td className="px-4 py-3 align-top">
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${scoreBadgeClass(
                    shift.match_score,
                    shift.is_match,
                  )}`}
                >
                  {shift.is_match && <CheckCircle2 className="h-3 w-3" />}
                  {shift.match_score.toFixed(0)}% · {shift.is_match ? shift.priority_label : 'No match'}
                </span>
                {showReasons && (
                  <div className="mt-1.5 space-y-0.5 text-[11px]">
                    {shift.match_reasons.slice(0, 2).map((r, i) => (
                      <div key={`m-${i}`} className="text-emerald-700">✓ {r}</div>
                    ))}
                    {shift.failed_reasons.slice(0, 2).map((r, i) => (
                      <div key={`f-${i}`} className="text-rose-600">✗ {r}</div>
                    ))}
                  </div>
                )}
              </td>
              <td className="px-4 py-3 align-top">
                <span
                  className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium capitalize ${
                    shift.availability_status === 'booked'
                      ? 'bg-emerald-100 text-emerald-800'
                      : shift.availability_status === 'available'
                      ? 'bg-blue-50 text-blue-700'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {shift.availability_status}
                </span>
              </td>
              <td className="px-4 py-3 align-top text-right">
                {shift.availability_status === 'available' && onBookAssisted ? (
                  <button
                    type="button"
                    onClick={() => onBookAssisted(shift)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-nhsp-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-nhsp-700"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Assisted Book
                  </button>
                ) : (
                  <span className="text-xs text-slate-400">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
