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

const APP_BAR_H = 64
const TAB_BAR_H = 40
const CHROME_H = APP_BAR_H + TAB_BAR_H // 104px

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

function indexForPath(pathname) {
  const exact = TABS.findIndex((tab) => tab.path === pathname)
  if (exact >= 0) return exact
  const prefix = TABS.findIndex(
    (tab) => tab.path !== '/portal' && pathname.startsWith(tab.path),
  )
  return prefix >= 0 ? prefix : 0
}

export default function MobilePatientShell() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const unreadMessages = useUnreadMessages()
  const [unpaidBills, setUnpaidBills] = useState(0)

  const trackRef = useRef(null)
  const tabBarRef = useRef(null)
  const tabRefs = useRef([])
  const paneRefs = useRef([])
  const activeIndexRef = useRef(indexForPath(location.pathname))
  const pathRef = useRef(location.pathname)
  const urlSyncTimer = useRef(null)
  const programmaticScrollRef = useRef(false)
  const programmaticTimer = useRef(null)

  const [activeIndex, setActiveIndex] = useState(activeIndexRef.current)
  const [visited, setVisited] = useState(() => new Set([activeIndexRef.current]))
  const [underline, setUnderline] = useState({ left: 0, width: 0 })

  const commitActive = useCallback((index) => {
    activeIndexRef.current = index
    setActiveIndex(index)
    setVisited((prev) => (prev.has(index) ? prev : new Set(prev).add(index)))
  }, [])

  const scrollToPane = useCallback((index, behavior = 'smooth') => {
    const container = trackRef.current
    const pane = paneRefs.current[index]
    if (!container || !pane) return
    programmaticScrollRef.current = true
    if (programmaticTimer.current) clearTimeout(programmaticTimer.current)
    programmaticTimer.current = setTimeout(() => {
      programmaticScrollRef.current = false
    }, 800)
    container.scrollTo({ left: pane.offsetLeft, behavior })
  }, [])

  const scheduleUrlSync = useCallback(
    (index) => {
      if (urlSyncTimer.current) clearTimeout(urlSyncTimer.current)
      urlSyncTimer.current = setTimeout(() => {
        const tab = TABS[index]
        if (pathRef.current !== tab.path) navigate(tab.path, { replace: true })
      }, 160)
    },
    [navigate],
  )

  // Unpaid bills badge
  const refreshBills = useCallback(async () => {
    try {
      const { data } = await api.get('/portal/invoices')
      setUnpaidBills(data.filter((invoice) => invoice.status === 'unpaid').length)
    } catch {
      // Best-effort badge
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

  useEffect(() => {
    pathRef.current = location.pathname
  }, [location.pathname])

  // Initial deep-link positioning
  useLayoutEffect(() => {
    const index = indexForPath(pathRef.current)
    commitActive(index)
    scrollToPane(index, 'auto')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // URL -> track sync
  useEffect(() => {
    const index = indexForPath(location.pathname)
    if (index === activeIndexRef.current) return
    commitActive(index)
    scrollToPane(index, 'smooth')
  }, [location.pathname, commitActive, scrollToPane])

  // Track -> active tab sync via IntersectionObserver
  useEffect(() => {
    const container = trackRef.current
    if (!container || typeof IntersectionObserver === 'undefined') return undefined
    const observer = new IntersectionObserver(
      (entries) => {
        if (programmaticScrollRef.current) return
        let best = null
        for (const entry of entries) {
          if (entry.isIntersecting && (!best || entry.intersectionRatio > best.intersectionRatio)) {
            best = entry
          }
        }
        if (!best) return
        const index = Number(best.target.dataset.index)
        if (Number.isNaN(index) || index === activeIndexRef.current) return
        commitActive(index)
        scheduleUrlSync(index)
      },
      { root: container, threshold: 0.6 },
    )
    paneRefs.current.forEach((pane) => {
      if (pane) observer.observe(pane)
    })
    return () => observer.disconnect()
  }, [commitActive, scheduleUrlSync])

  // Release programmatic scroll lock when scroll settles
  useEffect(() => {
    const track = trackRef.current
    if (!track) return undefined
    function handleScrollEnd() {
      programmaticScrollRef.current = false
      if (programmaticTimer.current) clearTimeout(programmaticTimer.current)
    }
    track.addEventListener('scrollend', handleScrollEnd)
    return () => track.removeEventListener('scrollend', handleScrollEnd)
  }, [])

  // Active tab -> sliding underline + keep tab scrolled into view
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

  // Realign on rotation / resize
  useEffect(() => {
    function handleResize() {
      const button = tabRefs.current[activeIndexRef.current]
      if (button) setUnderline({ left: button.offsetLeft, width: button.offsetWidth })
      scrollToPane(activeIndexRef.current, 'auto')
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [scrollToPane])

  useEffect(
    () => () => {
      if (urlSyncTimer.current) clearTimeout(urlSyncTimer.current)
      if (programmaticTimer.current) clearTimeout(programmaticTimer.current)
    },
    [],
  )

  // WhatsApp-style unread count in document title
  useEffect(() => {
    const base = document.title.replace(/^\(\d+\)\s*/, '')
    document.title = unreadMessages > 0 ? `(${unreadMessages}) ${base}` : base
    return () => {
      document.title = base
    }
  }, [unreadMessages])

  function selectTab(index) {
    const tab = TABS[index]
    commitActive(index)
    if (pathRef.current !== tab.path) navigate(tab.path, { replace: true })
    scrollToPane(index, 'smooth')
  }

  function handleLogout() {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="fixed inset-0 flex h-[100dvh] w-screen max-w-[100vw] flex-col overflow-hidden bg-slate-50">
      {/* App bar */}
      <header
        className="flex w-full shrink-0 items-center justify-between bg-brand-600 px-3 text-white shadow-sm"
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
        <div className="flex shrink-0 items-center gap-0.5">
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

      {/* Sticky tab bar with sliding underline */}
      <div className="relative z-10 w-full shrink-0 bg-brand-600 shadow-sm">
        <nav
          ref={tabBarRef}
          aria-label="Patient portal sections"
          className="scrollbar-hide relative flex w-full items-stretch overflow-x-auto overscroll-x-contain"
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
        className="scrollbar-hide relative flex w-full max-w-[100vw] flex-1 snap-x snap-mandatory overflow-x-auto overscroll-x-contain"
      >
        {TABS.map((tab, index) => {
          const { Component } = tab
          return (
            <section
              key={tab.key}
              ref={(el) => {
                paneRefs.current[index] = el
              }}
              data-index={index}
              aria-label={tab.label}
              aria-hidden={index !== activeIndex}
              className="w-screen min-w-full max-w-[100vw] shrink-0 basis-full box-border overflow-x-hidden overflow-y-auto snap-start snap-always"
              style={{ height: `calc(100dvh - ${CHROME_H}px)` }}
            >
              <div className="w-full max-w-full min-w-0 overflow-x-hidden break-words px-4 pb-24 pt-4">
                {visited.has(index) ? <Component /> : null}
              </div>
            </section>
          )
        })}
      </div>
    </div>
  )
}