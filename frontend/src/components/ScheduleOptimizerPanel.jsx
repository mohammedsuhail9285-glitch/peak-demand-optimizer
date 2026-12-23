import { useEffect, useState } from 'react'
import ReactECharts from 'echarts-for-react'
import { BatteryCharging, SlidersHorizontal, TrendingDown } from 'lucide-react'

const formatInr = (val) =>
  `₹${Number(val || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`

export default function ScheduleOptimizerPanel({ apiBase }) {
  const [shiftPct, setShiftPct] = useState(15)
  const [batteryKwh, setBatteryKwh] = useState(100)
  const [result, setResult] = useState(null)

  useEffect(() => {
    let active = true
    const batteryKw = Math.round(batteryKwh * 0.6)
    fetch(`${apiBase}/api/optimize-schedule`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        shiftable_pct: shiftPct,
        battery_kwh: batteryKwh,
        battery_kw: batteryKw,
      }),
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active && data) setResult(data)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [apiBase, shiftPct, batteryKwh])

  const option = result
    ? {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'axis',
          backgroundColor: '#0f172a',
          borderColor: '#334155',
          textStyle: { color: '#f1f5f9', fontSize: 12 },
        },
        legend: {
          data: ['Baseline Load (kVA)', 'Optimized Load (kVA)'],
          textStyle: { color: '#94a3b8', fontSize: 12 },
          top: 0,
          right: 10,
        },
        grid: { left: 48, right: 24, top: 40, bottom: 28 },
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: result.hours,
          axisLine: { lineStyle: { color: '#334155' } },
          axisLabel: { color: '#94a3b8', fontSize: 11 },
        },
        yAxis: {
          type: 'value',
          min: 200,
          max: 560,
          splitLine: { lineStyle: { color: '#1e293b' } },
          axisLabel: { color: '#94a3b8', fontSize: 11 },
        },
        series: [
          {
            name: 'Baseline Load (kVA)',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: result.baseline_kva,
            lineStyle: { width: 2, type: 'dashed', color: '#94a3b8' },
            markArea: {
              silent: true,
              data: [
                [
                  {
                    name: 'Peak ToD (+25%)',
                    xAxis: '06:00',
                    itemStyle: { color: 'rgba(239, 68, 68, 0.08)' },
                    label: { color: '#f87171', fontSize: 10, position: 'insideTop' },
                  },
                  { xAxis: '10:00' },
                ],
                [
                  {
                    name: 'Peak ToD (+25%)',
                    xAxis: '18:00',
                    itemStyle: { color: 'rgba(239, 68, 68, 0.08)' },
                    label: { color: '#f87171', fontSize: 10, position: 'insideTop' },
                  },
                  { xAxis: '22:00' },
                ],
              ],
            },
          },
          {
            name: 'Optimized Load (kVA)',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: result.optimized_kva,
            lineStyle: { width: 2.5, color: '#10b981' },
            areaStyle: {
              color: {
                type: 'linear',
                x: 0,
                y: 0,
                x2: 0,
                y2: 1,
                colorStops: [
                  { offset: 0, color: 'rgba(16, 185, 129, 0.28)' },
                  { offset: 1, color: 'rgba(16, 185, 129, 0.0)' },
                ],
              },
            },
            markLine: {
              symbol: 'none',
              silent: true,
              label: {
                formatter: `90% Limit (${result.warning_limit_kva} kVA)`,
                position: 'insideEndTop',
                color: '#f87171',
                fontSize: 11,
                fontWeight: 600,
              },
              lineStyle: { color: '#ef4444', type: 'dashed', width: 1.5 },
              data: [{ yAxis: result.warning_limit_kva }],
            },
          },
        ],
      }
    : null

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
            <SlidersHorizontal className="h-4 w-4 text-emerald-400" />
            AI Shift-Schedule & BESS Peak-Shaving Simulator
          </h2>
          <p className="text-xs text-slate-400">
            Simulate shifting peak ToD batch loads to 22:00–05:00 night rebate + battery peak shaving
          </p>
        </div>

        {result && (
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-1.5 text-xs">
              <span className="text-slate-400">Peak Shaved: </span>
              <span className="font-bold text-sky-300">
                -{result.savings.peak_shaved_kva} kVA ({result.savings.peak_reduction_pct}%)
              </span>
            </div>
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs">
              <span className="text-slate-400">Monthly Savings: </span>
              <span className="font-bold text-emerald-300">
                {formatInr(result.savings.monthly_savings_inr)}
              </span>
            </div>
            <div className="rounded-lg border border-emerald-500/20 bg-slate-950/60 px-3 py-1.5 text-xs">
              <span className="text-slate-400">Annual ROI: </span>
              <span className="font-bold text-emerald-400">
                {formatInr(result.savings.annual_savings_inr)}/yr
              </span>
            </div>
          </div>
        )}
      </div>

      <div className="mb-4 grid grid-cols-1 gap-4 rounded-lg border border-slate-800 bg-slate-950/50 p-4 sm:grid-cols-2">
        <div>
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 font-medium text-slate-300">
              <TrendingDown className="h-3.5 w-3.5 text-sky-400" />
              Deferrable Peak Batch Load Shift
            </span>
            <span className="font-bold text-sky-300">{shiftPct}%</span>
          </div>
          <input
            type="range"
            min={0}
            max={40}
            step={5}
            value={shiftPct}
            onChange={(e) => setShiftPct(Number(e.target.value))}
            className="h-2 w-full cursor-pointer accent-sky-400"
          />
          <div className="mt-1 flex justify-between text-[10px] text-slate-500">
            <span>0% (Baseline)</span>
            <span>20%</span>
            <span>40% (Max Shift)</span>
          </div>
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 font-medium text-slate-300">
              <BatteryCharging className="h-3.5 w-3.5 text-emerald-400" />
              BESS Peak-Shaving Capacity
            </span>
            <span className="font-bold text-emerald-300">{batteryKwh} kWh</span>
          </div>
          <input
            type="range"
            min={0}
            max={300}
            step={25}
            value={batteryKwh}
            onChange={(e) => setBatteryKwh(Number(e.target.value))}
            className="h-2 w-full cursor-pointer accent-emerald-400"
          />
          <div className="mt-1 flex justify-between text-[10px] text-slate-500">
            <span>0 kWh (No BESS)</span>
            <span>150 kWh</span>
            <span>300 kWh</span>
          </div>
        </div>
      </div>

      {option ? (
        <ReactECharts option={option} style={{ height: 280 }} notMerge={false} />
      ) : (
        <div className="flex h-[280px] items-center justify-center text-xs text-slate-400">
          Loading 24-hour optimization simulation...
        </div>
      )}
    </div>
  )
}
