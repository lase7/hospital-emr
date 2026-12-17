import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

/**
 * Global "Privacy Mode" for shared hospital workstations.
 *
 * When enabled, every element tagged with a `data-phi` attribute (patient
 * names, MRNs, emails, billing amounts, …) is blurred by a single CSS rule
 * (see `index.css`). The flag is mirrored onto `<html class="privacy-mode">`
 * so the blur reaches anything in the tree regardless of component depth — no
 * matter which page renders it.
 */
const STORAGE_KEY = 'emr.privacy_mode'
const PrivacyContext = createContext(null)

/** Read the persisted preference without throwing in restricted browsers. */
function readStoredPrivacy() {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'true'
  } catch {
    return false
  }
}

export function PrivacyProvider({ children }) {
  const [privacyMode, setPrivacyMode] = useState(readStoredPrivacy)

  // Reflect the state onto <html> so the global CSS rule can apply.
  useEffect(() => {
    document.documentElement.classList.toggle('privacy-mode', privacyMode)
    return () => document.documentElement.classList.remove('privacy-mode')
  }, [privacyMode])

  // Persist the preference so a shared workstation keeps the chosen default.
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, String(privacyMode))
    } catch {
      /* ignore storage failures (private browsing, quota, …) */
    }
  }, [privacyMode])

  const togglePrivacy = useCallback(() => setPrivacyMode((value) => !value), [])

  const value = useMemo(
    () => ({ privacyMode, setPrivacyMode, togglePrivacy }),
    [privacyMode, togglePrivacy],
  )

  return <PrivacyContext.Provider value={value}>{children}</PrivacyContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function usePrivacy() {
  const ctx = useContext(PrivacyContext)
  if (!ctx) {
    throw new Error('usePrivacy must be used within a PrivacyProvider')
  }
  return ctx
}
