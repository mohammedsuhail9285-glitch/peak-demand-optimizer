import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import EnergyWasteDetectivePanel from './EnergyWasteDetectivePanel'

vi.mock('echarts-for-react', () => ({
  default: () => <div data-testid="echarts-mock" />,
}))

const MOCK_REPORT_1 = {
  report_id: 'WD-1111AAAA',
  created_at: '2026-12-24T10:00:00+00:00',
  source_mode: 'combined',
  model_info: {
    anomaly_detector: 'scikit-learn IsolationForest (100 trees, contamination=0.03)',
    cost_engine: 'TNPDCL HT-I Deterministic Tariff Rules',
  },
  summary: {
    readings_analyzed: 210,
    ml_anomalies_detected: 7,
    issues_found: 2,
    overall_severity: 'Critical',
    total_estimated_monthly_loss_inr: 64200,
    avg_kva: 390.5,
    peak_kva: 532.0,
    avg_power_factor: 0.872,
  },
  issues: [
    {
      id: 'peak-1',
      category: 'Abnormal Peak Usage',
      severity: 'Critical',
      detection_method: 'ML: IsolationForest + TNPDCL 90% MD Threshold',
      machine_id: 'COMPRESSOR_02',
      occurrences: 12,
      metric_value: '532.0 kVA peak',
      threshold_value: '450 kVA (90% limit)',
      estimated_monthly_loss_inr: 48200,
      description: 'Detected 12 intervals breaching 450 kVA.',
      recommendation: 'Stagger COMPRESSOR_02 startup by 15-20 minutes.',
    },
    {
      id: 'pf-1',
      category: 'Poor Power Factor',
      severity: 'Medium',
      detection_method: 'Deterministic: TNPDCL < 0.90 PF Rule + ML Correlation',
      machine_id: 'RING_FRAME_01',
      occurrences: 8,
      metric_value: '0.885 avg',
      threshold_value: '>= 0.900 PF',
      estimated_monthly_loss_inr: 16000,
      description: 'Power factor dipped below 0.90.',
      recommendation: 'Inspect APFC capacitor bank stages.',
    },
  ],
  timeline: [
    { time: '10:00', actual_kva: 532.0, expected_kva: 380.0, power_factor: 0.87, is_anomaly: true },
  ],
}

const MOCK_REPORT_2 = {
  ...MOCK_REPORT_1,
  report_id: 'WD-2222BBBB',
  summary: {
    ...MOCK_REPORT_1.summary,
    overall_severity: 'Medium',
    total_estimated_monthly_loss_inr: 16000,
    issues_found: 1,
  },
  issues: [MOCK_REPORT_1.issues[1]],
}

describe('EnergyWasteDetectivePanel', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('loads latest saved report and renders severity, losses, charts, and recommendations', async () => {
    global.fetch = vi.fn((url) => {
      if (url.includes('/api/waste-detective/reports?')) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve([
              {
                report_id: 'WD-1111AAAA',
                created_at: MOCK_REPORT_1.created_at,
                source_mode: 'combined',
                readings_analyzed: 210,
                ml_anomalies_detected: 7,
                overall_severity: 'Critical',
                total_estimated_monthly_loss_inr: 64200,
              },
              {
                report_id: 'WD-2222BBBB',
                created_at: MOCK_REPORT_2.created_at,
                source_mode: 'historical',
                readings_analyzed: 180,
                ml_anomalies_detected: 2,
                overall_severity: 'Medium',
                total_estimated_monthly_loss_inr: 16000,
              },
            ]),
        })
      }
      if (url.includes('/api/waste-detective/reports/WD-1111AAAA')) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve(MOCK_REPORT_1) })
      }
      if (url.includes('/api/waste-detective/reports/WD-2222BBBB')) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve(MOCK_REPORT_2) })
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve(MOCK_REPORT_1) })
    })

    render(<EnergyWasteDetectivePanel apiBase="http://localhost:8000" />)

    await waitFor(() => {
      expect(screen.getByText('WD-1111AAAA')).toBeTruthy()
    })

    expect(screen.getByText('Abnormal Peak Usage')).toBeTruthy()
    expect(screen.getByText('Poor Power Factor')).toBeTruthy()
    expect(screen.getByText(/Stagger COMPRESSOR_02 startup/)).toBeTruthy()
    expect(screen.getAllByTestId('echarts-mock').length).toBe(2)

    // Switch to previous detection report
    const historySelect = screen.getByLabelText('Previous waste detection reports')
    fireEvent.change(historySelect, { target: { value: 'WD-2222BBBB' } })

    await waitFor(() => {
      expect(screen.getByText('WD-2222BBBB')).toBeTruthy()
    })
  })

  it('triggers a new waste scan when clicking Run Waste Scan', async () => {
    global.fetch = vi.fn((url, opts) => {
      if (url.includes('/api/waste-detective/reports?')) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve([]) })
      }
      if (url.includes('/api/waste-detective/analyze') && opts?.method === 'POST') {
        return Promise.resolve({ ok: true, json: () => Promise.resolve(MOCK_REPORT_1) })
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve(MOCK_REPORT_1) })
    })

    render(<EnergyWasteDetectivePanel apiBase="http://localhost:8000" />)

    await waitFor(() => {
      expect(screen.getByText('WD-1111AAAA')).toBeTruthy()
    })

    const scanBtn = screen.getByRole('button', { name: /Run Waste Scan/i })
    fireEvent.click(scanBtn)

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith(
        'http://localhost:8000/api/waste-detective/analyze?source=combined',
        { method: 'POST' },
      )
    })
  })
})
