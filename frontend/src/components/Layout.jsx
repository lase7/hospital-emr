import { useEffect, useRef, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ChevronDown, Eye, EyeOff, LogOut, Menu, Search, Shield, UserRound } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { PrivacyProvider, usePrivacy } from '../context/PrivacyContext'
import { roleLabel } from '../lib/roles'
import { commandShortcutLabel } from '../lib/platform'
import useUnreadMessages from '../lib/useUnreadMessages'
import { Phi } from './ui'
import Sidebar from './Sidebar'
import CommandPalette from './CommandPalette'

/** The app's own title (from index.html), restored when the badge clears. */
const BASE_TITLE =
  typeof document !== 'undefined' && document.title
    ? document.title
    : 'MGJ Hospital · EMR'

/**
 * One-click hide/show for Protected Health Information. Toggles the global
 * `privacy-mode` class, which blurs every `data-phi` element in the app.
 */
function PrivacyToggle() {
  const { privacyMode, togglePrivacy } = usePrivacy()
  const Icon = privacyMode ? EyeOff : Eye
  return (
    <button
      type="button"
      onClick={togglePrivacy}
      aria-pressed={privacyMode}
      aria-label={privacyMode ? 'Disable privacy mode' : 'Enable privacy mode'}
      title={
        privacyMode
          ? 'Privacy mode is on — click to reveal patient details'
          : 'Privacy mode is off — click to hide patient details'
      }
      className={`inline-flex items-center gap-2 rounded-full border py-1.5 pl-2.5 pr-2.5 text-xs font-medium transition ${
        privacyMode
          ? 'border-amber-300 bg-amber-50 text-amber-700 hover:bg-amber-100'
          : 'border-slate-200 bg-white text-slate-500 hover:border-slate-300 hover:text-slate-700'
      }`}
    >
      <Icon className="h-4 w-4" />
      <span className="hidden sm:inline">{privacyMode ? 'Hidden' : 'Privacy'}</span>
    </button>
  )
}

function UserMenu() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const navigate = useNavigate()

  useEffect(() => {
    function handleClick(event) {
      if (ref.current && !ref.current.contains(event.target)) setOpen(false)
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  const initials =
    user?.full_name
      ?.split(' ')
      .map((part) => part[0])
      .slice(0, 2)
      .join('')
      .toUpperCase() ?? 'U'

  function handleLogout() {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex items-center gap-2.5 rounded-full border border-slate-200 bg-white py-1 pl-1 pr-2.5 text-left transition hover:border-slate-300 hover:shadow-sm"
      >
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white">
          {initials}
        </span>
        <span className="hidden leading-tight sm:block">
          <span className="block text-xs font-semibold text-slate-700">
            {user?.full_name ?? 'Signed in'}
          </span>
          <span className="block text-[11px] text-slate-400">
            {roleLabel(user?.role)}
          </span>
        </span>
        <ChevronDown className="h-4 w-4 text-slate-400" />
      </button>

      {open ? (
        <div className="animate-fade-in absolute right-0 z-50 mt-2 w-60 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="border-b border-slate-100 px-4 py-3">
            <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-800">
              <UserRound className="h-3.5 w-3.5 text-slate-400" />
              {user?.full_name}
            </p>
            <p className="mt-0.5 truncate text-xs text-slate-500">
              <Phi>{user?.email}</Phi>
            </p>
            <p className="mt-1.5 inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
              <Shield className="h-3 w-3" />
              {roleLabel(user?.role)}
            </p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center gap-2 px-4 py-2.5 text-sm font-medium text-slate-600 transition hover:bg-rose-50 hover:text-rose-600"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      ) : null}
    </div>
  )
}

function LayoutShell() {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const location = useLocation()

  // Mounted globally so the Messages badge stays live on every page.
  const unreadCount = useUnreadMessages()

  // Close the mobile drawer whenever the route changes.
  useEffect(() => {
    setMobileOpen(false)
  }, [location.pathname])

  // WhatsApp-style document title: "(3) Medicore" while there are unread
  // messages, restored to the app's own title once the badge clears.
  useEffect(() => {
    document.title =
      unreadCount > 0 ? `(${unreadCount}) Medicore` : BASE_TITLE
  }, [unreadCount])

  // Global ⌘K / Ctrl+K command-palette shortcut.
  useEffect(() => {
    function handleKey(event) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setPaletteOpen((value) => !value)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [])

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex lg:shrink-0">
        <Sidebar unreadCount={unreadCount} />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="absolute inset-0 bg-slate-900/50"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="animate-fade-in relative z-10">
            <Sidebar
              onNavigate={() => setMobileOpen(false)}
              onClose={() => setMobileOpen(false)}
              showClose
              unreadCount={unreadCount}
            />
          </div>
        </div>
      ) : null}

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="relative z-40 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="leading-tight">
              <h1 className="text-sm font-semibold text-slate-800">
                Hospital EMR Console
              </h1>
              <p className="hidden text-xs text-slate-400 sm:block">
                Patient records at a glance
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 sm:gap-3">
            <PrivacyToggle />
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white py-1.5 pl-3 pr-2 text-slate-400 transition hover:border-slate-300 hover:text-slate-600"
              aria-label="Open command palette"
            >
              <Search className="h-4 w-4" />
              <span className="hidden text-xs sm:inline">Search…</span>
              <kbd className="hidden rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-400 md:inline">
                {commandShortcutLabel()}
              </kbd>
            </button>
            <UserMenu />
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-7xl px-4 py-6 lg:px-8">
            <Outlet />
          </div>
        </main>
      </div>

      {paletteOpen ? (
        <CommandPalette onClose={() => setPaletteOpen(false)} />
      ) : null}
    </div>
  )
}

/**
 * Provides the app-wide Privacy Mode state to the shell (top bar toggle) and
 * every page rendered through the <Outlet />, then renders the console.
 */
export default function Layout() {
  return (
    <PrivacyProvider>
      <LayoutShell />
    </PrivacyProvider>
  )
}
