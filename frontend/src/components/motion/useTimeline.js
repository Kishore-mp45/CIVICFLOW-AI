import { useLayoutEffect, useState, useSyncExternalStore } from 'react'

import { createTimeline } from './timeline'
import { useReducedMotion } from './useReducedMotion'

/**
 * Play, pause, replay and seek every CSS animation inside `rootRef.current`.
 *
 * `status` is `idle`, `playing`, `paused`, `ended` or `unsupported`. The root element also gets
 * `data-cf-timeline="<status>"`, which the stylesheet uses to show the finished frame when the
 * browser cannot drive the animations. `duration` is in milliseconds (0 when there is nothing to
 * play). With reduced motion the film is parked on its final frame and `reduced` is true.
 */
export function useTimeline(rootRef, { autoplay = true } = {}) {
  const reduced = useReducedMotion()
  const [timeline] = useState(createTimeline)
  const { status, duration } = useSyncExternalStore(
    timeline.subscribe,
    timeline.getSnapshot,
    timeline.getSnapshot,
  )

  useLayoutEffect(() => {
    timeline.attach(rootRef.current, { autoplay, reduced })
    return timeline.detach
  }, [timeline, rootRef, autoplay, reduced])

  return {
    status,
    duration,
    reduced,
    play: timeline.play,
    pause: timeline.pause,
    toggle: timeline.toggle,
    replay: timeline.replay,
    seek: timeline.seek,
    onFrame: timeline.onFrame,
  }
}
