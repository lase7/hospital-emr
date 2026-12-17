import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatCurrency } from '../lib/format'

/**
 * Operational-analytics charts for the staff command center.
 *
 * Colour is used sparingly (a calm teal for "settled", a single amber for
 * "outstanding") so the charts stay legible without turning the dashboard into
 * a sea of red/green.
 */
const COLORS = {
  paid: '#226d67', // brand-600
  unpaid: '#d97706', // amber-600
  scheduled: '#226d67', // brand-600
  completed: '#7dbfb9', // brand-300
  cancelled: '#cbd5e1', // slate-300
  grid: '#eef2f6',
  axis: '#94a3b8',
}

/** Compact naira formatter for Y-axis ticks (e.g. ₦120k). */
function compactCurrency(value, currency) {
  const amount = Number(value) || 0
  if (Math.abs(amount) >= 1_000_000) {
    return `${currency} ${(amount / 1_000_000).toFixed(1)}M`
  }
  if (Math.abs(amount) >= 1_000) {
    return `${currency} ${Math.round(amount / 1_000)}k`
  }
  return `${currency} ${amount}`
}

function RevenueTooltip({ active, payload, currency }) {
  if (!active || !payload?.length) return null
  const point = payload[0]?.payload
  return (
    <div className="rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-lg">
      <p className="mb-0.5 font-semibold text-slate-700">{point?.name}</p>
      <p className="font-semibold text-slate-800">
        {formatCurrency(point?.amount ?? 0, currency)}
      </p>
    </div>
  )
}

function DistributionTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const point = payload[0]
  return (
    <div className="rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-slate-700">{point?.name}</p>
      <p className="text-slate-600">
        {point?.value} appointment{point?.value === 1 ? '' : 's'}
      </p>
    </div>
  )
}

/** Paid vs. outstanding billing totals, as a clean single-series bar chart. */
export function RevenueBillingChart({ paid = 0, unpaid = 0, currency = 'NGN', height = 240 }) {
  const data = [
    { name: 'Paid', amount: paid, fill: COLORS.paid },
    { name: 'Unpaid', amount: unpaid, fill: COLORS.unpaid },
  ]
  const hasData = paid > 0 || unpaid > 0

  if (!hasData) {
    return (
      <div
        className="flex items-center justify-center text-sm text-slate-400"
        style={{ height }}
      >
        No billing activity yet.
      </div>
    )
  }

  return (
    <div style={{ width: '100%', height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 10, right: 8, bottom: 0, left: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={COLORS.grid} vertical={false} />
          <XAxis
            dataKey="name"
            tick={{ fontSize: 12, fill: COLORS.axis }}
            stroke={COLORS.grid}
            tickMargin={8}
          />
          <YAxis
            tick={{ fontSize: 11, fill: COLORS.axis }}
            stroke={COLORS.grid}
            width={64}
            tickFormatter={(value) => compactCurrency(value, currency)}
          />
          <Tooltip cursor={{ fill: '#f8fafc' }} content={<RevenueTooltip currency={currency} />} />
          <Bar dataKey="amount" radius={[6, 6, 0, 0]} maxBarSize={72}>
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.fill} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Appointment status mix as a calm donut (calm teal + neutral slate). */
export function AppointmentStatusChart({ data = [], height = 240 }) {
  const total = data.reduce((sum, item) => sum + (item.value || 0), 0)

  if (total === 0) {
    return (
      <div
        className="flex items-center justify-center text-sm text-slate-400"
        style={{ height }}
      >
        No appointments to show.
      </div>
    )
  }

  return (
    <div style={{ width: '100%', height }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius="55%"
            outerRadius="82%"
            paddingAngle={2}
            stroke="none"
          >
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.fill} />
            ))}
          </Pie>
          <Tooltip content={<DistributionTooltip />} />
          <Legend
            iconType="circle"
            wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}

export const CHART_COLORS = COLORS
