import { NavLink, useNavigate } from 'react-router-dom'
import { Activity, HeartPulse, LogOut, Stethoscope, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { NAV_GROUPS, navItemsFor } from '../lib/nav'
import { roleLabel } from '../lib/roles'

function NavItem({ to, label, icon: Icon, end, badge = 0, onNavigate }) {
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
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {badge > 0 ? (
        <span
          title={`${badge} unread message${badge === 1 ? '' : 's'}`}
          aria-label={`${badge} unread message${badge === 1 ? '' : 's'}`}
          className="inline-flex shrink-0 items-center justify-center rounded-full bg-emerald-500 px-2 py-0.5 text-xs font-bold text-white"
        >
          {badge > 99 ? '99+' : badge}
        </span>
      ) : null}
    </NavLink>
  )
}

export default function Sidebar({
  onNavigate,
  onClose,
  showClose = false,
  unreadCount = 0,
}) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const items = navItemsFor(user?.role)

  const initials =
    user?.full_name
      ?.split(' ')
      .map((part) => part[0])
      .slice(0, 2)
      .join('')
      .toUpperCase() ?? 'U'

  // Clear the stored token + React auth state, then return to the login screen.
  function handleLogout() {
    logout()
    onNavigate?.()
    navigate('/login', { replace: true })
  }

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
                <NavItem
                  key={item.to}
                  {...item}
                  badge={item.badgeKey === 'messages' ? unreadCount : 0}
                  onNavigate={onNavigate}
                />
              ))}
            </div>
          )
        })}
      </nav>

      {/* Account, sign out and status */}
      <div className="space-y-1 border-t border-white/5 px-3 py-4">
        <div className="flex items-center gap-3 rounded-lg px-2 py-1.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/15 text-xs font-semibold text-brand-200 ring-1 ring-brand-400/30">
            {initials}
          </span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate text-sm font-medium text-white">
              {user?.full_name ?? 'Signed in'}
            </p>
            <p className="truncate text-[11px] text-slate-400">
              {roleLabel(user?.role)}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-rose-500/10 hover:text-rose-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400/40"
        >
          <LogOut className="h-[18px] w-[18px] shrink-0" />
          <span>Log out</span>
        </button>

        <div className="flex items-center gap-2 px-3 pt-2 text-[11px] text-slate-400">
          <Activity className="h-3.5 w-3.5 text-emerald-400" />
          <span>API connected</span>
        </div>
        <p className="flex items-center gap-1.5 px-3 text-[10px] text-slate-500">
          <Stethoscope className="h-3 w-3" />
          Phase 4 &middot; v4.0.0
        </p>
      </div>
    </div>
  )
}
