import { useEffect, useRef, useState } from 'react'

export const canObserve = () => typeof IntersectionObserver !== 'undefined'

/**
 * Tells whether an element has scrolled into view. Without IntersectionObserver the element
 * counts as visible straight away, so content is never left hidden.
 */
export function useInView({ threshold = 0.2, rootMargin = '0px 0px -8% 0px', once = true } = {}) {
  const ref = useRef(null)
  const [inView, setInView] = useState(() => !canObserve())

  useEffect(() => {
    const element = ref.current
    if (!element || !canObserve()) return undefined
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setInView(true)
          if (once) observer.disconnect()
        } else if (!once) {
          setInView(false)
        }
      },
      { threshold, rootMargin },
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [threshold, rootMargin, once])

  return [ref, inView]
}
