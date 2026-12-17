import { useEffect, useRef } from 'react'

/**
 * Calls `callback` every `intervalMs` while `enabled`, but only while the tab is visible.
 * It also calls it once when the tab becomes visible again, so a returning user sees fresh data.
 */
export function usePolling(callback, intervalMs, enabled = true) {
  const saved = useRef(callback)
  useEffect(() => {
    saved.current = callback
  })

  useEffect(() => {
    if (!enabled) return undefined
    const tick = () => {
      if (document.visibilityState === 'visible') saved.current()
    }
    const timer = setInterval(tick, intervalMs)
    document.addEventListener('visibilitychange', tick)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [intervalMs, enabled])
}
