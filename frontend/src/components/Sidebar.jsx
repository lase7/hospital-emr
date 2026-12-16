import { NavLink } from 'react-router-dom'
import { Activity, HeartPulse, Stethoscope, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { NAV_GROUPS, navItemsFor } from '../lib/nav'

function NavItem({ to, label, icon: Icon, end, onNavigate }) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onNavigate}
      className={({ isActive }) =>
        `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
          isActive
            ? 'bg-brand-600 text-white shadow-sm'
            : 'text-slate-300 hover:bg-white/5 hover:text-white'
        }`
      }
    >
      <Icon className="h-[18px] w-[18px] shrink-0" />
      <span>{label}</span>
    </NavLink>
  )
}

export default function Sidebar({ onNavigate, onClose, showClose = false }) {
  const { user } = useAuth()
  const items = navItemsFor(user?.role)

  return (
    <div className="flex h-full w-64 flex-col bg-ink-950 text-white">
      {/* Brand */}
      <div className="flex items-center justify-between px-5 py-5">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500/15 text-brand-300 ring-1 ring-brand-400/30">
            <HeartPulse className="h-5 w-5" />
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold tracking-tight">MGJ Hospital</p>
            <p className="text-[11px] text-slate-400">Electronic Medical Records</p>
          </div>
        </div>
        {showClose ? (
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-white/5 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        ) : null}
      </div>

      {/* Primary navigation — role filtered */}
      <nav className="flex-1 space-y-4 overflow-y-auto px-3 pb-4">
        {NAV_GROUPS.map((group) => {
          const groupItems = items.filter((item) => item.group === group.key)
          if (groupItems.length === 0) return null
          return (
            <div key={group.key} className="space-y-1">
              <p className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                {group.label}
              </p>
              {groupItems.map((item) => (
                <NavItem key={item.to} {...item} onNavigate={onNavigate} />
              ))}
            </div>
          )
        })}
      </nav>

      {/* Footer note */}
      <div className="border-t border-white/5 px-5 py-4">
        <div className="flex items-center gap-2 text-[11px] text-slate-400">
          <Activity className="h-3.5 w-3.5 text-emerald-400" />
          <span>API connected</span>
        </div>
        <p className="mt-2 flex items-center gap-1.5 text-[10px] text-slate-500">
          <Stethoscope className="h-3 w-3" />
          Phase 3 &middot; v3.0.0
        </p>
      </div>
    </div>
  )
}
