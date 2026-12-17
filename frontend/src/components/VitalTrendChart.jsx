import { useMemo, useState } from 'react'
import { Activity, HeartPulse, Wind } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { NORMAL_RANGES, buildTrendData } from '../lib/vitals'
import { formatDateTime } from '../lib/format'

/**
 * Two clinically sensible views so tight-range metrics (SpO₂ 95-100 %,
 * temperature 36-38 °C) are never flattened against wide ones (BP mmHg):
 *   • cardio    – systolic / diastolic (mmHg) + heart rate (bpm)
 *   • pulmonary – SpO₂ (%) on the left axis + temperature (°C) on the right
 * Each view shades its normal-range reference band.
 */
const SCALES = {
  cardio: {
    label: 'BP & heart rate',
    icon: HeartPulse,
    series: [
      { key: 'systolic', name: 'Systolic', color: '#226d67', yAxisId: 'left', unit: 'mmHg' },
      { key: 'diastolic', name: 'Diastolic', color: '#0ea5e9', yAxisId: 'left', unit: 'mmHg' },
      { key: 'heartRate', name: 'Heart rate', color: '#d97706', yAxisId: 'right', unit: 'bpm' },
    ],
    axes: [
      { id: 'left', orientation: 'left', domain: [40, 190], unit: 'mmHg' },
      { id: 'right', orientation: 'right', domain: [40, 140], unit: 'bpm' },
    ],
    bands: [
      {
        yAxisId: 'left',
        from: NORMAL_RANGES.diastolic.min,
        to: NORMAL_RANGES.systolic.max,
        fill: '#226d67',
      },
      {
        yAxisId: 'right',
        from: NORMAL_RANGES.heartRate.min,
        to: NORMAL_RANGES.heartRate.max,
        fill: '#d97706',
      },
    ],
  },
  pulmonary: {
    label: 'Oxygen & temp',
    icon: Wind,
    series: [
      { key: 'spo2', name: 'SpO₂', color: '#0d9488', yAxisId: 'left', unit: '%' },
      { key: 'temperature', name: 'Temperature', color: '#d97706', yAxisId: 'right', unit: '°C' },
    ],
    axes: [
      { id: 'left', orientation: 'left', domain: [85, 100], unit: '%' },
      { id: 'right', orientation: 'right', domain: [34, 40], unit: '°C' },
    ],
    bands: [
      {
        yAxisId: 'left',
        from: NORMAL_RANGES.spo2.min,
        to: NORMAL_RANGES.spo2.max,
        fill: '#0d9488',
      },
      {
        yAxisId: 'right',
        from: NORMAL_RANGES.temperature.min,
        to: NORMAL_RANGES.temperature.max,
        fill: '#d97706',
      },
    ],
  },
}

const SCALE_KEYS = ['cardio', 'pulmonary']

/** Custom tooltip so we can show the full timestamp + units per series. */
function TrendTooltip({ active, payload, series }) {
  if (!active || !payload?.length) return null
  const point = payload[0]?.payload
  return (
    <div className="rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-lg">
      <p className="mb-1.5 font-semibold text-slate-700">
        {formatDateTime(point?.recordedAt)}
      </p>
      <ul className="space-y-0.5">
        {series.map((item) => {
          const entry = payload.find((p) => p.dataKey === item.key)
          if (!entry || entry.value == null) return null
          return (
            <li key={item.key} className="flex items-center gap-2 text-slate-600">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: item.color }}
              />
              <span className="flex-1">{item.name}</span>
              <span className="font-semibold text-slate-800">
                {entry.value}
                {item.unit ? (
                  <span className="ml-0.5 font-normal text-slate-400">{item.unit}</span>
                ) : null}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/**
 * Responsive, dual-scale vitals trend. The user switches between a
 * cardiovascular view (BP + heart rate) and a pulmonary view (SpO₂ +
 * temperature) so tight-range readings stay legible; each view shades its
 * normal-range reference band (mirroring the backend thresholds).
 */
export default function VitalTrendChart({ vitals, height = 280 }) {
  const data = useMemo(() => buildTrendData(vitals), [vitals])
  const [scaleKey, setScaleKey] = useState('cardio')
  const scale = SCALES[scaleKey]

  if (data.length === 0) {
    return (
      <div
        className="flex flex-col items-center justify-center gap-2 text-center text-sm text-slate-400"
        style={{ height }}
      >
        <Activity className="h-6 w-6 text-slate-300" />
        <p>No vitals recorded yet — trends will appear after the first reading.</p>
      </div>
    )
  }

  const hasSeriesData = data.some((row) =>
    scale.series.some((item) => row[item.key] != null),
  )

  return (
    <div>
      {/* Scale switcher — keeps low-range vitals from being flattened. */}
      <div
        role="tablist"
        aria-label="Vitals chart scale"
        className="mb-3 inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5"
      >
        {SCALE_KEYS.map((key) => {
          const option = SCALES[key]
          const Icon = option.icon
          const active = key === scaleKey
          return (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setScaleKey(key)}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? 'bg-white text-brand-700 shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {option.label}
            </button>
          )
        })}
      </div>

      <div style={{ width: '100%', height }}>
        {hasSeriesData ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: -10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef2f6" vertical={false} />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: '#94a3b8' }}
                stroke="#e2e8f0"
                minTickGap={28}
                tickMargin={8}
              />
              {scale.axes.map((axis) => (
                <YAxis
                  key={axis.id}
                  yAxisId={axis.id}
                  orientation={axis.orientation}
                  domain={axis.domain}
                  width={40}
                  tick={{ fontSize: 11, fill: '#94a3b8' }}
                  stroke="#e2e8f0"
                  label={{
                    value: axis.unit,
                    angle: axis.orientation === 'left' ? -90 : 90,
                    position: axis.orientation === 'left' ? 'insideLeft' : 'insideRight',
                    fill: '#94a3b8',
                    fontSize: 10,
                  }}
                />
              ))}
              <Tooltip content={<TrendTooltip series={scale.series} />} />
              <Legend iconType="plainline" wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />

              {/* Shaded normal-range band(s) for this view. */}
              {scale.bands.map((band) => (
                <ReferenceArea
                  key={`${band.yAxisId}-${band.from}-${band.to}`}
                  yAxisId={band.yAxisId}
                  y1={band.from}
                  y2={band.to}
                  fill={band.fill}
                  fillOpacity={0.1}
                  ifOverflow="extendDomain"
                />
              ))}

              {scale.series.map((item) => (
                <Line
                  key={item.key}
                  yAxisId={item.yAxisId}
                  type="monotone"
                  dataKey={item.key}
                  name={item.name}
                  stroke={item.color}
                  strokeWidth={2}
                  connectNulls
                  dot={{ r: 2, strokeWidth: 0, fill: item.color }}
                  activeDot={{ r: 4 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-slate-400">
            No {scale.label.toLowerCase()} readings recorded yet.
          </div>
        )}
      </div>

      <p className="mt-1 text-center text-[11px] text-slate-400">
        Shaded bands mark the normal reference range.
      </p>
    </div>
  )
}
