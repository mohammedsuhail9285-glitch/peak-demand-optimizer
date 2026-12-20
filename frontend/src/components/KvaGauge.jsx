import ReactECharts from 'echarts-for-react'
import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react'

export default function KvaGauge({
  liveKva = 0,
  predictedKva = 0,
  sanctionedKva = 500,
  riskLevel = 'NORMAL',
}) {
  const maxGauge = Math.max(600, Math.ceil(sanctionedKva * 1.25))
  const greenStop = (sanctionedKva * 0.8) / maxGauge
  const amberStop = (sanctionedKva * 0.9) / maxGauge

  const option = {
    backgroundColor: 'transparent',
    series: [
      {
        type: 'gauge',
        min: 0,
        max: maxGauge,
        splitNumber: 6,
        radius: '92%',
        center: ['50%', '58%'],
        startAngle: 205,
        endAngle: -25,
        axisLine: {
          lineStyle: {
            width: 18,
            color: [
              [greenStop, '#10b981'],
              [amberStop, '#f59e0b'],
              [1, '#ef4444'],
            ],
          },
        },
        pointer: {
          itemStyle: { color: '#f8fafc' },
          width: 5,
          length: '62%',
        },
        axisTick: {
          distance: -18,
          length: 6,
          lineStyle: { color: '#0b1120', width: 2 },
        },
        splitLine: {
          distance: -18,
          length: 18,
          lineStyle: { color: '#0b1120', width: 3 },
        },
        axisLabel: {
          color: '#94a3b8',
          distance: 24,
          fontSize: 11,
        },
        detail: {
          valueAnimation: true,
          formatter: '{value} kVA',
          color: '#f8fafc',
          fontSize: 22,
          fontWeight: 700,
          offsetCenter: [0, '36%'],
        },
        data: [{ value: Number(liveKva.toFixed(1)) }],
      },
    ],
  }

  const bannerConfig = {
    CRITICAL: {
      bg: 'bg-red-500/15 border-red-500/40 text-red-300',
      icon: ShieldAlert,
      title: 'CRITICAL BREACH RISK — 30-MIN FORECAST EXCEEDS 500 kVA',
      subtitle: `Predicted ${predictedKva.toFixed(1)} kVA. Immediate load shedding recommended within 10–15 mins.`,
    },
    WARNING: {
      bg: 'bg-amber-500/15 border-amber-500/40 text-amber-300',
      icon: AlertTriangle,
      title: 'WARNING — APPROACHING 90% DEMAND LIMIT (450 kVA)',
      subtitle: `30-min AI forecast at ${predictedKva.toFixed(1)} kVA. Prepare to stagger auxiliary compressors.`,
    },
    NORMAL: {
      bg: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300',
      icon: CheckCircle2,
      title: 'OPTIMAL — DEMAND WITHIN SAFE OPERATING BAND',
      subtitle: `30-min AI forecast at ${predictedKva.toFixed(1)} kVA (${((predictedKva / sanctionedKva) * 100).toFixed(0)}% of sanctioned).`,
    },
  }

  const currentBanner = bannerConfig[riskLevel] || bannerConfig.NORMAL
  const BannerIcon = currentBanner.icon

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
      <div className="mb-2 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-100">Live Plant Demand Gauge</h2>
          <p className="text-xs text-slate-400">
            Green &lt;80% ({sanctionedKva * 0.8} kVA) · Amber 80–90% · Red &gt;90% ({sanctionedKva * 0.9} kVA)
          </p>
        </div>
        <span className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300">
          Limit: {sanctionedKva} kVA
        </span>
      </div>

      <ReactECharts option={option} style={{ height: 255 }} notMerge={false} />

      <div className={`mt-2 flex items-start gap-3 rounded-lg border px-3.5 py-2.5 ${currentBanner.bg}`}>
        <BannerIcon className="mt-0.5 h-4 w-4 shrink-0" />
        <div className="text-xs leading-relaxed">
          <div className="font-semibold tracking-wide">{currentBanner.title}</div>
          <div className="opacity-90">{currentBanner.subtitle}</div>
        </div>
      </div>
    </div>
  )
}
