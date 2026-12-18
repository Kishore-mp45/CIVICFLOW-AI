import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { Brand } from '@/components/layout/Brand'
import { canObserve } from '@/components/motion/useInView'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/**
 * The landing page header. It sits on the ivory page at first and turns navy once the visitor
 * scrolls. A one-pixel sentinel at the top of the page tells it when, so there is no scroll
 * listener. Without IntersectionObserver it simply stays ivory.
 */
export function LandingHeader() {
  const sentinelRef = useRef(null)
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const sentinel = sentinelRef.current
    if (!sentinel || !canObserve()) return undefined
    const observer = new IntersectionObserver(([entry]) => setScrolled(!entry.isIntersecting), {
      threshold: 0,
    })
    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [])

  return (
    <>
      <div ref={sentinelRef} aria-hidden="true" className="cf-sentinel" />
      <header className={cn('cf-header', scrolled && 'cf-dark')} data-scrolled={scrolled}>
        <div className="cf-container cf-header__inner">
          <Brand />
          <nav aria-label="Main" className="cf-header__nav">
            <a href="#how" className="cf-nav-link">
              How it works
            </a>
            <a href="#capabilities" className="cf-nav-link">
              Capabilities
            </a>
            <Button asChild variant="ghost">
              <Link to="/login">Sign in</Link>
            </Button>
            <Button asChild className="cf-header__join">
              <Link to="/register">Create account</Link>
            </Button>
          </nav>
        </div>
      </header>
    </>
  )
}
