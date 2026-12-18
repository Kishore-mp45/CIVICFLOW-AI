import { useEffect, useRef } from 'react'

/**
 * Plays a finished film again each time it scrolls back into view, so a visitor who scrolls past
 * and returns sees it move again without any controls. It acts only on the moment of re-entry,
 * never while the film is still in view, so a film that has just ended does not loop.
 *
 * `inView` must come from a `useInView` that is not `once`; `timeline` is what `useTimeline` returned.
 */
export function useReplayOnView(inView, { status, reduced, replay }) {
  const wasInView = useRef(inView)

  useEffect(() => {
    const entered = inView && !wasInView.current
    wasInView.current = inView
    if (entered && status === 'ended' && !reduced) replay()
  }, [inView, status, reduced, replay])
}
