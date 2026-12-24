import { useCallback, useEffect, useState } from 'react'
import ReactECharts from 'echarts-for-react'
import {
  AlertOctagon,
  Clock,
  Cpu,
  History,
  IndianRupee,
  Search,
  ShieldAlert,
  Sparkles,
} from 'lucide-react'

const formatInr = (val) =>
  `₹${Number(val || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`

const SEVERITY_STYLES = {
  Critical: 'border-red-500/40 bg-red-500/15 text-red-300',
  High: 'border-orange-500/40 bg-orange-500/15 text-orange-300',
  Medium: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  Low: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
}

export default function EnergyWasteDetectivePanel({ apiBase }) {
  const [sourceMode, setSourceMode] = useState('combined')
  const [report, setReport] = useState(null)
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const fetchHistory = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/api/waste-detective/reports?limit=12`)
      if (res.ok) {
        const rows = await res.json()
        setHistory(rows)
        return rows
      }
    } catch {
      // ignore initial offline state
    }
    return []
  }, [apiBase])

  const loadSavedReport = async (reportId) => {
    if (!reportId) return
    setLoading(true)
    setError('')
    try {
      const res = await fetch(`${apiBase}/api/waste-detective/reports/${reportId}`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setReport(data)
    } catch (err) {
      setError(`Could not load report ${reportId}: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }

  const runAnalysis = useCallback(
    async (mode = sourceMode) => {
      setLoading(true)
      setError('')
      try {
        const res = await fetch(`${apiBase}/api/waste-detective/analyze?source=${mode}`, {
          method: 'POST',
        })
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = await res.json()
        setReport(data)
        await fetchHistory()
      } catch (err) {
        setError(`Waste analysis failed: ${err.message}`)
      } finally {
        setLoading(false)
      }
    },
    [apiBase, fetchHistory, sourceMode],
  )

  useEffect(() => {
    let active = true
    fetchHistory().then((rows) => {
      if (!active) return
      if (rows.length > 0) {
        loadSavedReport(rows[0].report_id)
      } else {
        runAnalysis('combined')
      }
    })
    return () => {
      active = false
    }
  }, [fetchHistory, runAnalysis])

  const timelineOption = report
    ? {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'axis',
          backgroundColor: '#0f172a',
          borderColor: '#334155',
          textStyle: { color: '#f1f5f9', fontSize: 12 },
        },
        legend: {
          data: ['Actual kVA', 'Expected Baseline', 'ML Anomaly'],
          textStyle: { color: '#94a3b8', fontSize: 11 },
          top: 0,
          right: 8,
        },
        grid: { left: 46, right: 18, top: 36, bottom: 26 },
        xAxis: {
          type: 'category',
          data: report.timeline.map((p) => p.time),
          axisLine: { lineStyle: { color: '#334155' } },
          axisLabel: { color: '#94a3b8', fontSize: 10 },
        },
        yAxis: {
          type: 'value',
          min: (val) => Math.max(100, Math.floor((val.min - 20) / 20) * 20),
          splitLine: { lineStyle: { color: '#1e293b' } },
          axisLabel: { color: '#94a3b8', fontSize: 10 },
        },
        series: [
          {
            name: 'Actual kVA',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: report.timeline.map((p) => p.actual_kva),
            lineStyle: { width: 2, color: '#38bdf8' },
          },
          {
            name: 'Expected Baseline',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: report.timeline.map((p) => p.expected_kva),
            lineStyle: { width: 2, type: 'dashed', color: '#94a3b8' },
          },
          {
            name: 'ML Anomaly',
            type: 'scatter',
            symbolSize: 9,
            itemStyle: { color: '#ef4444', borderColor: '#fecaca', borderWidth: 1.5 },
            data: report.timeline.map((p) => (p.is_anomaly ? p.actual_kva : null)),
          },
        ],
      }
    : null

  const lossBarOption = report
    ? {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'axis',
          axisPointer: { type: 'shadow' },
          backgroundColor: '#0f172a',
          borderColor: '#334155',
          textStyle: { color: '#f1f5f9', fontSize: 12 },
          valueFormatter: (val) => formatInr(val),
        },
        grid: { left: 60, right: 16, top: 20, bottom: 42 },
        xAxis: {
          type: 'category',
          data: report.issues.map((i) => i.category.replace(' Consumption', '')),
          axisLine: { lineStyle: { color: '#334155' } },
          axisLabel: { color: '#94a3b8', fontSize: 10, interval: 0, rotate: 12 },
        },
        yAxis: {
          type: 'value',
          splitLine: { lineStyle: { color: '#1e293b' } },
          axisLabel: {
            color: '#94a3b8',
            fontSize: 10,
            formatter: (v) => `₹${Math.round(v / 1000)}k`,
          },
        },
        series: [
          {
            name: 'Est. Monthly Loss',
            type: 'bar',
            barMaxWidth: 38,
            data: report.issues.map((i) => ({
              value: i.estimated_monthly_loss_inr,
              itemStyle: {
                borderRadius: [6, 6, 0, 0],
                color:
                  i.severity === 'Critical'
                    ? '#ef4444'
                    : i.severity === 'High'
                      ? '#f97316'
                      : i.severity === 'Medium'
                        ? '#f59e0b'
                        : '#10b981',
              },
            })),
          },
        ],
      }
    : null

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
      {/* Section Header + Controls */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
            <Search className="h-4 w-4 text-sky-400" />
            AI Energy Waste Detective
          </h2>
          <p className="text-xs text-slate-400">
            IsolationForest ML anomaly scoring + deterministic TNPDCL HT-I financial waste estimation
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Analysis data source"
            value={sourceMode}
            onChange={(e) => setSourceMode(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="combined">Combined (Live + Historical)</option>
            <option value="live">Live Window Only</option>
            <option value="historical">Historical Baseline Only</option>
          </select>

          <button
            type="button"
            onClick={() => runAnalysis(sourceMode)}
            disabled={loading}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {loading ? 'Scanning...' : 'Run Waste Scan'}
          </button>

          {history.length > 0 && (
            <div className="flex items-center gap-1.5">
              <History className="h-3.5 w-3.5 text-slate-400" />
              <select
                aria-label="Previous waste detection reports"
                value={report?.report_id || ''}
                onChange={(e) => loadSavedReport(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
              >
                {history.map((item) => (
                  <option key={item.report_id} value={item.report_id}>
                    {item.report_id} · {item.overall_severity} ·{' '}
                    {new Date(item.created_at).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {report ? (
        <div className="space-y-5">
          {/* Summary KPI Strip */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Report & Source</span>
                <Clock className="h-3.5 w-3.5 text-slate-400" />
              </div>
              <div className="mt-1 text-sm font-bold text-slate-100">{report.report_id}</div>
              <div className="mt-0.5 text-[11px] text-slate-400 capitalize">
                {report.source_mode} · {report.summary.readings_analyzed} intervals
              </div>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>ML Anomalies (IsolationForest)</span>
                <Cpu className="h-3.5 w-3.5 text-sky-400" />
              </div>
              <div className="mt-1 text-sm font-bold text-sky-300">
                {report.summary.ml_anomalies_detected} flagged
              </div>
              <div className="mt-0.5 text-[11px] text-slate-400">
                Avg PF: {report.summary.avg_power_factor.toFixed(3)} · Peak: {report.summary.peak_kva} kVA
              </div>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Overall Severity</span>
                <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
              </div>
              <div className="mt-1.5">
                <span
                  className={`inline-block rounded-md border px-2 py-0.5 text-xs font-bold ${
                    SEVERITY_STYLES[report.summary.overall_severity] || SEVERITY_STYLES.Low
                  }`}
                >
                  {report.summary.overall_severity}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-slate-400">
                {report.summary.issues_found} waste patterns detected
              </div>
            </div>

            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3">
              <div className="flex items-center justify-between text-[11px] text-red-300">
                <span>Est. Monthly Waste Loss</span>
                <IndianRupee className="h-3.5 w-3.5 text-red-400" />
              </div>
              <div className="mt-1 text-base font-bold text-red-300">
                {formatInr(report.summary.total_estimated_monthly_loss_inr)}
              </div>
              <div className="mt-0.5 text-[11px] text-red-300/75">
                TNPDCL HT-I deterministic cost
              </div>
            </div>
          </div>

          {/* Charts Row */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3.5 lg:col-span-7">
              <div className="mb-1 text-xs font-semibold text-slate-200">
                Consumption Baseline Deviation & ML Anomaly Timeline
              </div>
              <ReactECharts option={timelineOption} style={{ height: 230 }} notMerge />
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3.5 lg:col-span-5">
              <div className="mb-1 text-xs font-semibold text-slate-200">
                Estimated Monthly Financial Loss by Category (₹)
              </div>
              {report.issues.length > 0 ? (
                <ReactECharts option={lossBarOption} style={{ height: 230 }} notMerge />
              ) : (
                <div className="flex h-[230px] items-center justify-center text-xs text-slate-400">
                  No financial waste detected in this window.
                </div>
              )}
            </div>
          </div>

          {/* Detected Issues & Recommendations */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold tracking-wider text-slate-300 uppercase">
                Detected Energy Waste Issues & Actionable Recommendations
              </h3>
              <span className="text-[11px] text-slate-500">
                {report.model_info?.anomaly_detector}
              </span>
            </div>

            {report.issues.map((issue) => (
              <div
                key={issue.id}
                className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-bold ${
                        SEVERITY_STYLES[issue.severity] || SEVERITY_STYLES.Low
                      }`}
                    >
                      <AlertOctagon className="h-3 w-3" />
                      {issue.severity}
                    </span>
                    <span className="text-sm font-semibold text-slate-100">{issue.category}</span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                      {issue.machine_id}
                    </span>
                  </div>

                  <div className="text-xs font-bold text-red-400">
                    Est. Loss: {formatInr(issue.estimated_monthly_loss_inr)}/mo
                  </div>
                </div>

                <p className="mt-2 text-xs text-slate-300">{issue.description}</p>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2 text-[11px]">
                  <span className="text-emerald-300">
                    <strong>Action:</strong> {issue.recommendation}
                  </span>
                  <span className="text-slate-500">{issue.detection_method}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/40 p-8 text-center text-xs text-slate-400">
          Running AI Energy Waste Detective scan...
        </div>
      )}
    </div>
  )
}
