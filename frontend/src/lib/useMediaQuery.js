import { useEffect, useState } from 'react'

/**
 * Subscribe to a CSS media query and re-render when it flips.
 *
 * Used by the patient portal layout to swap between the desktop console and
 * the mobile swipeable shell at the 768px (`md`) breakpoint. The initial value
 * is read synchronously so there is no wrong-layout flash on first paint.
 */
export default function useMediaQuery(query) {
  const [matches, setMatches] = useState(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return false
    return window.matchMedia(query).matches
  })

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined
    const mql = window.matchMedia(query)
    const handleChange = (event) => setMatches(event.matches)
    // Re-read in case the query changed between render and effect.
    setMatches(mql.matches)
    mql.addEventListener('change', handleChange)
    return () => mql.removeEventListener('change', handleChange)
  }, [query])

  return matches
}
