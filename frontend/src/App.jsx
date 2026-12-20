import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, Flame, Gauge, IndianRupee, ShieldCheck, Wifi, WifiOff, Zap } from 'lucide-react'
import AlertLogPanel from './components/AlertLogPanel'
import BillAuditPanel from './components/BillAuditPanel'
import ForecastChart from './components/ForecastChart'
import KvaGauge from './components/KvaGauge'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'
const WS_URL = API_BASE.replace(/^http/, 'ws') + '/ws/live'

function formatTimeLabel(isoStr) {
  if (!isoStr) return ''
  const dt = new Date(isoStr)
  return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export default function App() {
  const [wsStatus, setWsStatus] = useState('CONNECTING')
  const [sanctionedKva, setSanctionedKva] = useState(500)
  const [warningLimit, setWarningLimit] = useState(450)
  const [liveKva, setLiveKva] = useState(0)
  const [predictedKva, setPredictedKva] = useState(0)
  const [powerFactor, setPowerFactor] = useState(0.93)
  const [riskLevel, setRiskLevel] = useState('NORMAL')
  const [penaltyAvoided, setPenaltyAvoided] = useState(0)
  const [alerts, setAlerts] = useState([])
  const [seriesData, setSeriesData] = useState([])
  const [spiking, setSpiking] = useState(false)
  const wsRef = useRef(null)

  const pushTelemetryPoint = useCallback((payload) => {
    const reading = payload.reading || payload.latest
    if (!reading) return

    const kvaVal = Number(reading.kva || 0)
    const predVal = Number(payload.predicted_kva_30m || kvaVal)

    setLiveKva(kvaVal)
    setPredictedKva(predVal)
    setPowerFactor(Number(reading.power_factor || 0.93))
    setRiskLevel(payload.risk_level || 'NORMAL')
    setPenaltyAvoided(Number(payload.total_penalty_avoided_inr || 0))
    if (Array.isArray(payload.alerts)) {
      setAlerts(payload.alerts)
    }

    setSeriesData((prev) => {
      const next = [
        ...prev,
        {
          timeLabel: formatTimeLabel(reading.timestamp),
          actualKva: kvaVal,
          predictedKva: predVal,
        },
      ]
      return next.slice(-30)
    })
  }, [])

  // Initial state hydration
  useEffect(() => {
    let active = true
    fetch(`${API_BASE}/api/state`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active || !data) return
        if (data.plant) {
          setSanctionedKva(data.plant.sanctioned_kva || 500)
          setWarningLimit(data.plant.warning_limit_kva || 450)
        }
        const recent = (data.recent_readings || []).slice(-20).map((r) => ({
          timeLabel: formatTimeLabel(r.timestamp),
          actualKva: Number(r.kva),
          predictedKva: Number(data.predicted_kva_30m || r.kva),
        }))
        if (recent.length > 0) setSeriesData(recent)
        if (data.latest) {
          setLiveKva(Number(data.latest.kva || 0))
          setPowerFactor(Number(data.latest.power_factor || 0.93))
        }
        setPredictedKva(Number(data.predicted_kva_30m || 0))
        setRiskLevel(data.risk_level || 'NORMAL')
        setPenaltyAvoided(Number(data.total_penalty_avoided_inr || 0))
        setAlerts(data.alerts || [])
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  // Live WebSocket stream with auto-reconnect
  useEffect(() => {
    let disposed = false
    let reconnectTimer = null

    const connect = () => {
      if (disposed) return
      setWsStatus('CONNECTING')
      const ws = new WebSocket(WS_URL)
      wsRef.current = ws

      ws.onopen = () => {
        if (!disposed) setWsStatus('LIVE')
      }

      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data)
          pushTelemetryPoint(payload)
        } catch {
          // ignore malformed frames
        }
      }

      ws.onclose = () => {
        if (disposed) return
        setWsStatus('OFFLINE')
        reconnectTimer = setTimeout(connect, 2500)
      }

      ws.onerror = () => {
        ws.close()
      }
    }

    connect()

    return () => {
      disposed = true
      if (reconnectTimer) clearTimeout(reconnectTimer)
      if (wsRef.current) wsRef.current.close()
    }
  }, [pushTelemetryPoint])

  const handleSimulateSpike = async () => {
    setSpiking(true)
    try {
      const res = await fetch(`${API_BASE}/api/demo/spike`, { method: 'POST' })
      if (res.ok) {
        const data = await res.json()
        if (data.triggered_alert) {
          setAlerts((prev) => [data.triggered_alert, ...prev.filter((a) => a.id !== data.triggered_alert.id)])
        }
      }
    } finally {
      setTimeout(() => setSpiking(false), 600)
    }
  }

  const pfHealthy = powerFactor >= 0.9

  return (
    <div className="min-h-screen bg-[#0B1120] text-slate-100">
      {/* Header Bar */}
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-[#0B1120]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/15 ring-1 ring-emerald-500/40">
              <Zap className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold tracking-tight text-white">VoltGuard</h1>
                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold tracking-wider text-slate-300 uppercase">
                  TNPDCL HT-I
                </span>
              </div>
              <p className="text-xs text-slate-400">AI Peak-Demand & Energy Tariff Optimizer</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
                wsStatus === 'LIVE'
                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                  : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
              }`}
            >
              {wsStatus === 'LIVE' ? (
                <Wifi className="h-3.5 w-3.5 animate-pulse" />
              ) : (
                <WifiOff className="h-3.5 w-3.5" />
              )}
              WS: {wsStatus}
            </span>

            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs font-medium text-slate-200">
              <ShieldCheck className="h-3.5 w-3.5 text-sky-400" />
              Sanctioned: {sanctionedKva} kVA
            </span>

            <button
              type="button"
              onClick={handleSimulateSpike}
              disabled={spiking}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-red-600 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-red-900/30 transition hover:bg-red-500 active:scale-[0.98] disabled:opacity-60"
            >
              <Flame className="h-3.5 w-3.5" />
              {spiking ? 'Injecting Surge...' : 'Simulate Peak Spike'}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-5 px-4 py-6 sm:px-6">
        {/* KPI Strip (4 Cards) */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Live Demand</span>
              <Activity className="h-4 w-4 text-sky-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {liveKva.toFixed(1)} <span className="text-sm font-medium text-slate-400">kVA</span>
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {((liveKva / sanctionedKva) * 100).toFixed(1)}% of sanctioned capacity
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>30-Min AI Forecast</span>
              <Gauge
                className={`h-4 w-4 ${
                  riskLevel === 'CRITICAL'
                    ? 'text-red-400'
                    : riskLevel === 'WARNING'
                      ? 'text-amber-400'
                      : 'text-emerald-400'
                }`}
              />
            </div>
            <div
              className={`mt-2 text-2xl font-bold ${
                riskLevel === 'CRITICAL'
                  ? 'text-red-400'
                  : riskLevel === 'WARNING'
                    ? 'text-amber-400'
                    : 'text-emerald-400'
              }`}
            >
              {predictedKva.toFixed(1)} <span className="text-sm font-medium text-slate-400">kVA</span>
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              90% Warning Limit: {warningLimit} kVA
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Power Factor</span>
              <Zap className={`h-4 w-4 ${pfHealthy ? 'text-emerald-400' : 'text-amber-400'}`} />
            </div>
            <div className={`mt-2 text-2xl font-bold ${pfHealthy ? 'text-emerald-400' : 'text-amber-400'}`}>
              {powerFactor.toFixed(2)}
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {pfHealthy ? 'Above 0.90 TNPDCL threshold' : 'Below 0.90 — PF penalty risk'}
            </div>
          </div>

          <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-4 shadow">
            <div className="flex items-center justify-between text-xs text-emerald-300">
              <span>Est. Monthly Penalty Avoided</span>
              <IndianRupee className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-emerald-300">
              ₹{Number(penaltyAvoided || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}
            </div>
            <div className="mt-1 text-[11px] text-emerald-300/70">
              Cumulative via proactive alerts
            </div>
          </div>
        </section>

        {/* Row 1: Gauge + Live vs Forecast Line Chart */}
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <KvaGauge
              liveKva={liveKva}
              predictedKva={predictedKva}
              sanctionedKva={sanctionedKva}
              riskLevel={riskLevel}
            />
          </div>
          <div className="lg:col-span-7">
            <ForecastChart
              seriesData={seriesData}
              warningLimit={warningLimit}
              sanctionedKva={sanctionedKva}
            />
          </div>
        </section>

        {/* Row 2: PDF Bill Audit + WhatsApp Alert Log */}
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <BillAuditPanel apiBase={API_BASE} />
          <AlertLogPanel alerts={alerts} />
        </section>
      </main>
    </div>
  )
}
