import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CornerDownLeft, Search, UserRound, Users } from 'lucide-react'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'
import { navItemsFor } from '../lib/nav'
import { can } from '../lib/roles'
import { patientName } from '../lib/format'

/**
 * Global command palette (⌘K / Ctrl+K).
 *
 * Staff can jump to any page they can access and search patients by name or
 * MRN; patients get a jump-to-section list for the portal.
 */
export default function CommandPalette({ onClose }) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [query, setQuery] = useState('')
  const [patients, setPatients] = useState([])
  const [searching, setSearching] = useState(false)
  const [active, setActive] = useState(0)
  const inputRef = useRef(null)
  const listRef = useRef(null)

  const canSearchPatients = can(user?.role, 'viewPatients')

  // Focus the search input on mount (the palette is mounted fresh on open).
  useEffect(() => {
    const id = requestAnimationFrame(() => inputRef.current?.focus())
    return () => cancelAnimationFrame(id)
  }, [])

  // Lock background scroll while the palette is open.
  useEffect(() => {
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previous
    }
  }, [])

  // Pages the signed-in role may reach, filtered by the query.
  const pageResults = useMemo(() => {
    const term = query.trim().toLowerCase()
    return navItemsFor(user?.role)
      .filter((item) => !term || item.label.toLowerCase().includes(term))
      .map((item) => ({ type: 'page', ...item }))
  }, [user?.role, query])

  // Debounced patient lookup (staff only).
  useEffect(() => {
    const term = query.trim()
    if (!canSearchPatients || term.length < 2) return undefined
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get('/patients/search', {
          params: { q: term },
          signal: controller.signal,
        })
        setPatients(data.slice(0, 6))
      } catch (err) {
        if (err.name !== 'CanceledError' && err.code !== 'ERR_CANCELED') {
          setPatients([])
        }
      } finally {
        setSearching(false)
      }
    }, 250)
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [query, canSearchPatients])

  // Flat list (pages first, then patients) backing keyboard navigation. Each
  // row carries a stable `index` used for the active-row highlight.
  const results = useMemo(() => {
    const pages = pageResults.map((item) => ({ type: 'page', ...item }))
    const patientRows = canSearchPatients
      ? patients.map((patient) => ({
          type: 'patient',
          id: patient.id,
          label: patientName(patient),
          mrn: patient.mrn,
        }))
      : []
    return [...pages, ...patientRows].map((item, index) => ({ ...item, index }))
  }, [pageResults, patients, canSearchPatients])

  // Keep the active row visible while arrowing through the list.
  useEffect(() => {
    const node = listRef.current?.querySelector('[data-active="true"]')
    node?.scrollIntoView({ block: 'nearest' })
  }, [active])

  const runResult = useCallback(
    (item) => {
      if (!item) return
      if (item.type === 'patient') navigate(`/patients/${item.id}`)
      else navigate(item.to)
      onClose()
    },
    [navigate, onClose],
  )

  function handleKeyDown(event) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((index) => Math.min(index + 1, Math.max(results.length - 1, 0)))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((index) => Math.max(index - 1, 0))
    } else if (event.key === 'Enter') {
      event.preventDefault()
      runResult(results[active])
    } else if (event.key === 'Escape') {
      event.preventDefault()
      onClose()
    }
  }

  function handleQueryChange(event) {
    const value = event.target.value
    setQuery(value)
    setActive(0)
    const term = value.trim()
    if (canSearchPatients && term.length >= 2) {
      setSearching(true)
    } else {
      setSearching(false)
      setPatients([])
    }
  }

  const pageItems = results.filter((item) => item.type === 'page')
  const patientItems = results.filter((item) => item.type === 'patient')

  function Row({ item, icon: Icon, description }) {
    const isActive = item.index === active
    return (
      <button
        type="button"
        data-active={isActive}
        onMouseEnter={() => setActive(item.index)}
        onClick={() => runResult(item)}
        className={`flex w-full items-center gap-3 px-4 py-2.5 text-left text-sm transition ${
          isActive ? 'bg-brand-50 text-brand-800' : 'text-slate-600 hover:bg-slate-50'
        }`}
      >
        <span
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
            isActive ? 'bg-brand-100 text-brand-700' : 'bg-slate-100 text-slate-500'
          }`}
        >
          <Icon className="h-4 w-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{item.label}</span>
          {description ? (
            <span className="block truncate text-xs text-slate-400">{description}</span>
          ) : null}
        </span>
        {isActive ? <CornerDownLeft className="h-3.5 w-3.5 text-brand-500" /> : null}
      </button>
    )
  }

  return (
    <div
      className="fixed inset-0 z-[60] flex items-start justify-center bg-slate-900/40 px-4 py-20 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        className="animate-scale-in w-full max-w-xl overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-900/5"
      >
        {/* Search input */}
        <div className="flex items-center gap-3 border-b border-slate-100 px-4 py-3">
          <Search className="h-4 w-4 shrink-0 text-slate-400" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={handleQueryChange}
            onKeyDown={handleKeyDown}
            placeholder={
              canSearchPatients
                ? 'Search pages and patients…'
                : 'Jump to a portal section…'
            }
            className="min-w-0 flex-1 border-0 bg-transparent text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none"
          />
          {searching ? (
            <span className="text-xs text-slate-400">Searching…</span>
          ) : (
            <kbd className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
              esc
            </kbd>
          )}
        </div>

        {/* Results */}
        <div ref={listRef} className="max-h-80 overflow-y-auto py-1">
          {results.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-slate-400">
              {query.trim()
                ? `No matches for “${query.trim()}”.`
                : 'No destinations available.'}
            </p>
          ) : null}

          {pageItems.length > 0 ? (
            <>
              <p className="px-4 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Go to
              </p>
              {pageItems.map((item) => (
                <Row
                  key={`page-${item.to}`}
                  item={item}
                  icon={item.icon}
                  description={item.group === 'portal' ? 'Patient portal' : 'Staff console'}
                />
              ))}
            </>
          ) : null}

          {patientItems.length > 0 ? (
            <>
              <p className="px-4 pb-1 pt-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Patients
              </p>
              {patientItems.map((item) => (
                <Row
                  key={`patient-${item.id}`}
                  item={item}
                  icon={UserRound}
                  description={item.mrn}
                />
              ))}
            </>
          ) : null}

          {!canSearchPatients && query.trim().length === 0 ? (
            <p className="flex items-center gap-2 px-4 py-3 text-xs text-slate-400">
              <Users className="h-3.5 w-3.5" />
              Patient search is available to clinical staff.
            </p>
          ) : null}
        </div>

        {/* Footer hint */}
        <div className="flex items-center justify-between gap-3 border-t border-slate-100 bg-slate-50 px-4 py-2 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1">
            <kbd className="rounded border border-slate-200 bg-white px-1 py-0.5">↑</kbd>
            <kbd className="rounded border border-slate-200 bg-white px-1 py-0.5">↓</kbd>
            to navigate
          </span>
          <span className="inline-flex items-center gap-1">
            <kbd className="rounded border border-slate-200 bg-white px-1 py-0.5">↵</kbd>
            to select
          </span>
        </div>
      </div>
    </div>
  )
}
