import { BellRing, CheckCircle, MessageSquareWarning } from 'lucide-react'

const formatInr = (val) =>
  `₹${Number(val || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`

export default function AlertLogPanel({ alerts = [] }) {
  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
            <MessageSquareWarning className="h-4 w-4 text-amber-400" />
            WhatsApp Alert & Intervention Log
          </h2>
          <p className="text-xs text-slate-400">
            Automated 15-min cooldown dispatch when 30-min AI forecast breaches 90% limit
          </p>
        </div>
        <span className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300">
          {alerts.length} {alerts.length === 1 ? 'Alert' : 'Alerts'}
        </span>
      </div>

      {alerts.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-lg border border-slate-800/80 bg-slate-950/40 p-8 text-center">
          <CheckCircle className="mb-2 h-7 w-7 text-emerald-500/70" />
          <p className="text-sm font-medium text-slate-300">No Active Breach Interventions</p>
          <p className="mt-1 max-w-sm text-xs text-slate-400">
            All 30-minute LightGBM forecasts are below 450 kVA. Click{' '}
            <span className="font-semibold text-red-400">Simulate Peak Spike</span> in the header to test
            a live WhatsApp dispatch.
          </p>
        </div>
      ) : (
        <div className="max-h-[410px] space-y-2.5 overflow-y-auto pr-1">
          {alerts.map((alert) => {
            const isCritical = alert.alert_type === 'CRITICAL_BREACH'
            const timeStr = new Date(alert.timestamp).toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit',
            })
            return (
              <div
                key={alert.id}
                className={`rounded-lg border p-3.5 transition ${
                  isCritical
                    ? 'border-red-500/35 bg-red-500/10'
                    : 'border-amber-500/35 bg-amber-500/10'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <BellRing
                      className={`h-4 w-4 ${isCritical ? 'text-red-400' : 'text-amber-400'}`}
                    />
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wider uppercase ${
                        isCritical
                          ? 'bg-red-500/20 text-red-300'
                          : 'bg-amber-500/20 text-amber-300'
                      }`}
                    >
                      {alert.alert_type.replace('_', ' ')}
                    </span>
                    <span className="text-xs font-semibold text-slate-200">
                      Predicted: {alert.predicted_kva} kVA
                    </span>
                  </div>
                  <div className="flex items-center gap-2 text-[11px] text-slate-400">
                    <span className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {alert.channel}
                    </span>
                    <span>{timeStr}</span>
                  </div>
                </div>

                <p className="mt-2 text-xs font-medium text-slate-100">
                  Action: {alert.recommended_action}
                </p>

                <div className="mt-2 flex items-center justify-between text-[11px]">
                  <span className="text-slate-400">Source: {alert.machine_id}</span>
                  <span className="font-semibold text-emerald-400">
                    Est. Saved: {formatInr(alert.penalty_avoided_inr)}
                  </span>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
