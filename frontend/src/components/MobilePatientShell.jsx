import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { HeartPulse, LogOut, UserRound } from 'lucide-react'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'
import useUnreadMessages from '../lib/useUnreadMessages'
import { PORTAL_BILLS_CHANGED } from '../lib/portalEvents'

import PortalOverview from '../pages/PortalOverview'
import PortalAppointments from '../pages/PortalAppointments'
import PortalRecords from '../pages/PortalRecords'
import PortalMessages from '../pages/PortalMessages'
import PortalBilling from '../pages/PortalBilling'
import PortalScriptural from '../pages/PortalScriptural'
import PortalCommunity from '../pages/PortalCommunity'
import PortalCircles from '../pages/PortalCircles'
import PortalPrivacy from '../pages/PortalPrivacy'
import PortalProfile from '../pages/PortalProfile'

/**
 * Mobile-first patient portal: a WhatsApp-style, swipeable tab shell that is
 * only mounted on screens narrower than the `md` (768px) breakpoint.
 *
 * Layout:
 *   • teal app bar  (64px) — hospital title + Profile / Logout shortcuts
 *   • sticky tab bar (40px) — one short label per portal section + badges
 *   • a horizontal, CSS scroll-snap track (100dvh - 104px) whose full-width
 *     panes each host an existing portal page and scroll vertically on their
 *     own — so swiping and scrolling never fight each other.
 *
 * Navigation is two-way: swiping updates the active tab + underline and the
 * URL, while tapping a tab (or deep-linking to e.g. /portal/billing) scrolls
 * the track to the matching pane. Heavy pages are mounted lazily on first
 * visit and then kept alive so their state survives swipes.
 */

const APP_BAR_H = 64
const TAB_BAR_H = 40
const CHROME_H = APP_BAR_H + TAB_BAR_H // 104px — pane height = calc(100dvh - 104px)

/** Portal sections, in swipe order. `badge` maps to a live counter. */
const TABS = [
  { key: 'overview', label: 'Home', path: '/portal', Component: PortalOverview },
  { key: 'appointments', label: 'Visits', path: '/portal/appointments', Component: PortalAppointments },
  { key: 'records', label: 'Records', path: '/portal/records', Component: PortalRecords },
  { key: 'messages', label: 'Messages', path: '/portal/messages', Component: PortalMessages, badge: 'messages' },
  { key: 'billing', label: 'Bills', path: '/portal/billing', Component: PortalBilling, badge: 'bills' },
  { key: 'scriptural', label: 'Faith', path: '/portal/scriptural', Component: PortalScriptural },
  { key: 'community', label: 'Community', path: '/portal/community', Component: PortalCommunity },
  { key: 'circles', label: 'Circles', path: '/portal/circles', Component: PortalCircles },
  { key: 'privacy', label: 'Privacy', path: '/portal/privacy', Component: PortalPrivacy },
  { key: 'profile', label: 'Profile', path: '/portal/profile', Component: PortalProfile },
]

const PROFILE_INDEX = TABS.findIndex((tab) => tab.key === 'profile')

/** Resolve a URL path to its tab index (exact match, then prefix, else Home). */
function indexForPath(pathname) {
  const exact = TABS.findIndex((tab) => tab.path === pathname)
  if (exact >= 0) return exact
  const prefix = TABS.findIndex(
    (tab) => tab.path !== '/portal' && pathname.startsWith(tab.path),
  )
  return prefix >= 0 ? prefix : 0
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value))
}

export default function MobilePatientShell() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  // Live, WhatsApp-style counters for the tab bar.
  const unreadMessages = useUnreadMessages()
  const [unpaidBills, setUnpaidBills] = useState(0)

  const trackRef = useRef(null) // horizontal scroll-snap container
  const tabBarRef = useRef(null) // horizontal tab strip
  const tabRefs = useRef([]) // one ref per tab button (for the underline)
  const activeIndexRef = useRef(indexForPath(location.pathname))
  const pathRef = useRef(location.pathname)
  const urlSyncTimer = useRef(null)
  const rafRef = useRef(null)

  const [activeIndex, setActiveIndex] = useState(activeIndexRef.current)
  // Panes are mounted on first visit, then kept alive so state survives swipes.
  const [visited, setVisited] = useState(() => new Set([activeIndexRef.current]))
  const [underline, setUnderline] = useState({ left: 0, width: 0 })

  /** Single source of truth for "which tab is active" + lazy pane mounting. */
  const commitActive = useCallback((index) => {
    activeIndexRef.current = index
    setActiveIndex(index)
    setVisited((prev) => (prev.has(index) ? prev : new Set(prev).add(index)))
  }, [])

  // ---- unpaid-bills badge -------------------------------------------------
  const refreshBills = useCallback(async () => {
    try {
      const { data } = await api.get('/portal/invoices')
      setUnpaidBills(data.filter((invoice) => invoice.status === 'unpaid').length)
    } catch {
      // A badge is best-effort — never disrupt the shell on a failed fetch.
    }
  }, [])

  useEffect(() => {
    refreshBills()
    function handleBillsChanged(event) {
      const count = event?.detail?.unpaidCount
      if (typeof count === 'number') setUnpaidBills(count)
      else refreshBills()
    }
    window.addEventListener(PORTAL_BILLS_CHANGED, handleBillsChanged)
    return () => window.removeEventListener(PORTAL_BILLS_CHANGED, handleBillsChanged)
  }, [refreshBills])

  // ---- keep a ref of the current path (for cheap no-op navigation guards) --
  useEffect(() => {
    pathRef.current = location.pathname
  }, [location.pathname])

  // ---- initial position: honour a deep link without an animation ----------
  useLayoutEffect(() => {
    const track = trackRef.current
    const index = indexForPath(pathRef.current)
    commitActive(index)
    if (track) track.scrollLeft = index * track.clientWidth
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ---- URL -> track: deep links and in-page <Link>s scroll the panes ------
  useEffect(() => {
    const index = indexForPath(location.pathname)
    if (index === activeIndexRef.current) return
    const track = trackRef.current
    if (track) {
      const target = index * track.clientWidth
      if (Math.abs(track.scrollLeft - target) > 4) {
        track.scrollTo({ left: target, behavior: 'smooth' })
      }
    }
    commitActive(index)
  }, [location.pathname, commitActive])

  // ---- track -> URL + active tab: fires while the user swipes ------------
  const handleScroll = useCallback(() => {
    if (rafRef.current) return
    rafRef.current = requestAnimationFrame(() => {
      rafRef.current = null
      const track = trackRef.current
      if (!track) return
      const width = track.clientWidth || 1
      const index = clamp(Math.round(track.scrollLeft / width), 0, TABS.length - 1)
      if (index === activeIndexRef.current) return

      commitActive(index)
      // Reflect the settled tab in the URL (replace, so we don't pollute
      // history with every intermediate swipe).
      if (urlSyncTimer.current) clearTimeout(urlSyncTimer.current)
      urlSyncTimer.current = setTimeout(() => {
        const tab = TABS[index]
        if (pathRef.current !== tab.path) navigate(tab.path, { replace: true })
      }, 160)
    })
  }, [commitActive, navigate])

  // ---- active tab -> sliding underline + keep the tab visible ------------
  useLayoutEffect(() => {
    const button = tabRefs.current[activeIndex]
    if (!button) return
    setUnderline({ left: button.offsetLeft, width: button.offsetWidth })

    const bar = tabBarRef.current
    if (bar) {
      const target = button.offsetLeft - (bar.clientWidth - button.offsetWidth) / 2
      bar.scrollTo({ left: Math.max(0, target), behavior: 'smooth' })
    }
  }, [activeIndex])

  // ---- realign on rotation / resize --------------------------------------
  useEffect(() => {
    function handleResize() {
      const button = tabRefs.current[activeIndexRef.current]
      if (button) setUnderline({ left: button.offsetLeft, width: button.offsetWidth })
      const track = trackRef.current
      if (track) track.scrollLeft = activeIndexRef.current * track.clientWidth
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  // ---- cleanup pending timers --------------------------------------------
  useEffect(
    () => () => {
      if (urlSyncTimer.current) clearTimeout(urlSyncTimer.current)
      if (rafRef.current) cancelAnimationFrame(rafRef.current)
    },
    [],
  )

  // ---- WhatsApp-style document title (unread count) ----------------------
  useEffect(() => {
    const base = document.title.replace(/^\(\d+\)\s*/, '')
    document.title = unreadMessages > 0 ? `(${unreadMessages}) ${base}` : base
    return () => {
      document.title = base
    }
  }, [unreadMessages])

  /** Tap a tab: update state + URL and smoothly scroll to its pane. */
  function selectTab(index) {
    const track = trackRef.current
    const tab = TABS[index]
    commitActive(index)
    if (pathRef.current !== tab.path) navigate(tab.path, { replace: true })
    if (!track) return
    const target = index * track.clientWidth
    if (Math.abs(track.scrollLeft - target) > 4) {
      track.scrollTo({ left: target, behavior: 'smooth' })
    }
  }

  function handleLogout() {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex h-[100dvh] flex-col overflow-hidden bg-slate-50">
      {/* App bar */}
      <header
        className="flex shrink-0 items-center justify-between bg-brand-600 px-3 text-white shadow-sm"
        style={{ height: APP_BAR_H }}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/15 ring-1 ring-white/20">
            <HeartPulse className="h-5 w-5" />
          </span>
          <div className="min-w-0 leading-tight">
            <p className="truncate text-sm font-semibold tracking-tight">MGJ Hospital</p>
            <p className="truncate text-[11px] text-white/70">Patient Portal</p>
          </div>
        </div>
        <div className="flex items-center gap-0.5">
          <button
            type="button"
            onClick={() => selectTab(PROFILE_INDEX)}
            aria-label="My profile"
            title="My profile"
            className="flex h-11 w-11 items-center justify-center rounded-full text-white/90 transition hover:bg-white/15 active:bg-white/25"
          >
            <UserRound className="h-5 w-5" />
          </button>
          <button
            type="button"
            onClick={handleLogout}
            aria-label="Log out"
            title="Log out"
            className="flex h-11 w-11 items-center justify-center rounded-full text-white/90 transition hover:bg-white/15 active:bg-white/25"
          >
            <LogOut className="h-5 w-5" />
          </button>
        </div>
      </header>

      {/* Sticky tab bar with a sliding underline */}
      <div className="relative z-10 shrink-0 bg-brand-600 shadow-sm">
        <nav
          ref={tabBarRef}
          aria-label="Patient portal sections"
          className="scrollbar-hide flex items-stretch overflow-x-auto overscroll-x-contain"
          style={{ height: TAB_BAR_H }}
        >
          {TABS.map((tab, index) => {
            const badge =
              tab.badge === 'messages'
                ? unreadMessages
                : tab.badge === 'bills'
                  ? unpaidBills
                  : 0
            const active = index === activeIndex
            return (
              <button
                key={tab.key}
                type="button"
                ref={(el) => {
                  tabRefs.current[index] = el
                }}
                onClick={() => selectTab(index)}
                aria-current={active ? 'page' : undefined}
                className={`relative flex shrink-0 items-center gap-1.5 px-4 text-sm font-medium transition-colors ${
                  active ? 'text-white' : 'text-white/70 hover:text-white'
                }`}
              >
                <span className="whitespace-nowrap">{tab.label}</span>
                {badge > 0 ? (
                  <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-white px-1.5 text-[11px] font-bold leading-none text-brand-700">
                    {badge > 99 ? '99+' : badge}
                  </span>
                ) : null}
              </button>
            )
          })}
          {/* Sliding underline indicator (scrolls with the strip). */}
          <span
            aria-hidden="true"
            className="pointer-events-none absolute bottom-0 h-0.5 rounded-full bg-white transition-all duration-300 ease-out"
            style={{ left: underline.left, width: underline.width }}
          />
        </nav>
      </div>

      {/* Swipeable pane track */}
      <div
        ref={trackRef}
        onScroll={handleScroll}
        className="scrollbar-hide flex flex-1 snap-x snap-mandatory overflow-x-auto overscroll-x-contain"
      >
        {TABS.map((tab, index) => {
          const { Component } = tab
          return (
            <section
              key={tab.key}
              aria-label={tab.label}
              aria-hidden={index !== activeIndex}
              className="min-w-full shrink-0 snap-start snap-always overflow-y-auto"
              style={{ height: `calc(100dvh - ${CHROME_H}px)` }}
            >
              <div className="px-4 pb-24 pt-4">
                {visited.has(index) ? <Component /> : null}
              </div>
            </section>
          )
        })}
      </div>
    </div>
  )
}
