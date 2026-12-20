import ReactECharts from 'echarts-for-react'

export default function ForecastChart({ seriesData = [], warningLimit = 450, sanctionedKva = 500 }) {
  const timestamps = seriesData.map((d) => d.timeLabel)
  const actuals = seriesData.map((d) => d.actualKva)
  const predicted = seriesData.map((d) => d.predictedKva)

  const option = {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#0f172a',
      borderColor: '#334155',
      textStyle: { color: '#f1f5f9', fontSize: 12 },
    },
    legend: {
      data: ['Actual kVA', '30-Min AI Forecast'],
      textStyle: { color: '#94a3b8', fontSize: 12 },
      top: 0,
      right: 10,
    },
    grid: {
      left: 48,
      right: 24,
      top: 38,
      bottom: 28,
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: timestamps,
      axisLine: { lineStyle: { color: '#334155' } },
      axisLabel: { color: '#94a3b8', fontSize: 11 },
    },
    yAxis: {
      type: 'value',
      min: 150,
      max: (val) => Math.max(sanctionedKva + 80, Math.ceil(val.max / 20) * 20),
      splitLine: { lineStyle: { color: '#1e293b' } },
      axisLabel: { color: '#94a3b8', fontSize: 11, formatter: '{value}' },
    },
    series: [
      {
        name: 'Actual kVA',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: actuals,
        lineStyle: { width: 2.5, color: '#38bdf8' },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(56, 189, 248, 0.25)' },
              { offset: 1, color: 'rgba(56, 189, 248, 0.0)' },
            ],
          },
        },
      },
      {
        name: '30-Min AI Forecast',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: predicted,
        lineStyle: { width: 2.5, type: 'dashed', color: '#f59e0b' },
        markLine: {
          symbol: 'none',
          silent: true,
          label: {
            formatter: `90% Limit (${warningLimit} kVA)`,
            position: 'insideEndTop',
            color: '#f87171',
            fontSize: 11,
            fontWeight: 600,
          },
          lineStyle: { color: '#ef4444', type: 'dashed', width: 1.5 },
          data: [{ yAxis: warningLimit }],
        },
      },
    ],
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
      <div className="mb-2 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            Live Demand vs. 30-Min LightGBM Forecast
          </h2>
          <p className="text-xs text-slate-400">
            Real-time 2s telemetry stream with 90% sanctioned-demand breach threshold
          </p>
        </div>
        <span className="rounded-md border border-sky-500/30 bg-sky-500/10 px-2.5 py-1 text-xs font-medium text-sky-300">
          LightGBM Horizon: +30m
        </span>
      </div>

      <ReactECharts option={option} style={{ height: 315 }} notMerge={false} />
    </div>
  )
}
