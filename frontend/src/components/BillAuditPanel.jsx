import { useRef, useState } from 'react'
import { FileText, IndianRupee, Lightbulb, Sparkles, UploadCloud } from 'lucide-react'

const formatInr = (val) =>
  `₹${Number(val || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`

export default function BillAuditPanel({ apiBase }) {
  const fileInputRef = useRef(null)
  const [audit, setAudit] = useState(null)
  const [loading, setLoading] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const [error, setError] = useState('')
  const [fileName, setFileName] = useState('')

  const runSampleAudit = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await fetch(`${apiBase}/api/parse-bill?use_sample=true`, { method: 'POST' })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setAudit(data)
      setFileName('Sample_TNPDCL_HT1_Bill.pdf')
    } catch (err) {
      setError(`Failed to load sample bill: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }

  const uploadPdf = async (file) => {
    if (!file) return
    setLoading(true)
    setError('')
    try {
      const formData = new FormData()
      formData.append('file', file)
      const res = await fetch(`${apiBase}/api/parse-bill`, {
        method: 'POST',
        body: formData,
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setAudit(data)
      setFileName(file.name)
    } catch (err) {
      setError(`PDF parse failed: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files?.[0]
    if (file) uploadPdf(file)
  }

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
            <FileText className="h-4 w-4 text-emerald-400" />
            PDF Utility Bill Audit (TNPDCL HT-I)
          </h2>
          <p className="text-xs text-slate-400">
            Extracts MD, ToD Peak & Power Factor penalties using PyMuPDF
          </p>
        </div>

        <button
          type="button"
          onClick={runSampleAudit}
          disabled={loading}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25 disabled:opacity-50"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Load Sample TNPDCL Bill
        </button>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragOver(true)
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-4 py-5 text-center transition ${
          dragOver
            ? 'border-emerald-400 bg-emerald-500/10'
            : 'border-slate-700 bg-slate-950/50 hover:border-slate-500'
        }`}
      >
        <UploadCloud className="mb-2 h-6 w-6 text-slate-400" />
        <p className="text-xs font-medium text-slate-300">
          {loading
            ? 'Parsing TNPDCL HT-I PDF...'
            : fileName
              ? `Audited: ${fileName} (drop another PDF to replace)`
              : 'Drag & drop an industrial electricity bill PDF here, or click to browse'}
        </p>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,application/pdf"
          className="hidden"
          onChange={(e) => uploadPdf(e.target.files?.[0])}
        />
      </div>

      {error && (
        <div className="mt-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {audit ? (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
              <div className="text-[11px] text-slate-400">Contract / Recorded MD</div>
              <div className="mt-0.5 text-sm font-semibold text-slate-100">
                {audit.inputs.contract_kva} /{' '}
                <span className={audit.charges_inr.excess_kva > 0 ? 'text-red-400' : 'text-emerald-400'}>
                  {audit.inputs.recorded_md_kva} kVA
                </span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
              <div className="text-[11px] text-slate-400">Total / Peak Units</div>
              <div className="mt-0.5 text-sm font-semibold text-slate-100">
                {Number(audit.inputs.total_kwh).toLocaleString('en-IN')} kWh
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
              <div className="text-[11px] text-slate-400">Power Factor</div>
              <div
                className={`mt-0.5 text-sm font-semibold ${
                  audit.inputs.power_factor < 0.9 ? 'text-amber-400' : 'text-emerald-400'
                }`}
              >
                {audit.inputs.power_factor.toFixed(2)}
              </div>
            </div>
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-2.5">
              <div className="text-[11px] text-red-300">Avoidable Waste</div>
              <div className="mt-0.5 flex items-center gap-0.5 text-sm font-bold text-red-300">
                {formatInr(audit.charges_inr.avoidable_waste)}
              </div>
            </div>
          </div>

          <div className="space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs">
            <div className="mb-1 flex items-center justify-between font-semibold text-slate-200">
              <span>Itemized Waste & Tariff Breakdown</span>
              <span className="flex items-center gap-1 text-slate-400">
                <IndianRupee className="h-3 w-3" /> Total Bill: {formatInr(audit.charges_inr.total_bill)}
              </span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>Excess MD Penalty (2× ₹608/kVA above {audit.inputs.contract_kva} kVA)</span>
              <span className="font-semibold text-red-400">
                {formatInr(audit.charges_inr.excess_md_penalty)}
              </span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>ToD Peak Surcharge (+25% on {Number(audit.inputs.peak_kwh).toLocaleString('en-IN')} kWh)</span>
              <span className="font-semibold text-amber-400">
                {formatInr(audit.charges_inr.tod_peak_surcharge)}
              </span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>Power Factor Penalty (1.5% per 0.01 below 0.90)</span>
              <span className="font-semibold text-amber-400">
                {formatInr(audit.charges_inr.pf_penalty)}
              </span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Night ToD Rebate (-5% 22:00–05:00)</span>
              <span className="font-medium text-emerald-400">
                -{formatInr(audit.charges_inr.tod_night_rebate)}
              </span>
            </div>
          </div>

          <div className="space-y-1.5 rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
              <Lightbulb className="h-3.5 w-3.5" />
              Actionable Load-Shifting Recommendations
            </div>
            <ul className="space-y-1 text-xs text-slate-300">
              {audit.recommendations.map((tip, idx) => (
                <li key={idx} className="leading-relaxed">
                  • {tip}
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : (
        <div className="mt-4 rounded-lg border border-slate-800/80 bg-slate-950/40 p-4 text-center text-xs text-slate-400">
          Click <span className="font-semibold text-emerald-300">Load Sample TNPDCL Bill</span> or drop a PDF
          above to inspect itemized demand penalties and ToD savings.
        </div>
      )}
    </div>
  )
}
