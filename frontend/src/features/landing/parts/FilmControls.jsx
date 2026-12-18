import { PauseIcon, PlayIcon, RotateCcwIcon } from 'lucide-react'
import { useEffect, useRef } from 'react'

import { cn } from '@/lib/utils'

// The scrubber moves in 1000 steps, whatever the length of the film. Keyboard arrows move by
// one step of 5 (half a percent); Page Up and Page Down move further.
const STEPS = 1000

const capitalise = (text) => text.charAt(0).toUpperCase() + text.slice(1)

function clock(ms) {
  const seconds = Math.round(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/**
 * Play or pause, replay and a scrubber for an animation driven by `useTimeline`.
 *
 * Pass the object `useTimeline` returned as `timeline`. Nothing is shown when there is nothing to
 * control: reduced motion (the film rests on its final frame), a browser that cannot drive the
 * animations, or no animations at all.
 *
 * The scrubber is a native `<input type="range">`, so keyboard and screen reader support come
 * from the browser. It follows the film by writing to the element directly each frame, not
 * through React state. Dragging pauses the film; letting go resumes it if it was playing.
 *
 * `name` goes into every label ("Pause animation", "Animation progress"). Give each film on a
 * page its own name, so screen reader users can tell the sets of controls apart.
 */
export function FilmControls({ timeline, name = 'animation', className }) {
  const { status, duration, reduced, toggle, replay, pause, play, seek, onFrame } = timeline
  const rangeRef = useRef(null)
  const timeRef = useRef(null)
  const resumeAfterDrag = useRef(false)
  const visible = !reduced && status !== 'unsupported' && duration > 0
  const playing = status === 'playing'

  useEffect(() => {
    if (!visible) return undefined
    return onFrame(({ time, duration: total }) => {
      const range = rangeRef.current
      if (!range) return
      const fraction = total ? Math.min(1, time / total) : 0
      range.value = String(Math.round(fraction * STEPS))
      range.style.setProperty('--cf-scrub', `${(fraction * 100).toFixed(2)}%`)
      range.setAttribute('aria-valuetext', `${clock(time)} of ${clock(total)}`)
      if (timeRef.current) timeRef.current.textContent = `${clock(time)} / ${clock(total)}`
    })
  }, [visible, onFrame])

  if (!visible) return null

  return (
    <div
      role="group"
      aria-label={`${capitalise(name)} controls`}
      className={cn('cf-film-controls', className)}
    >
      <button
        type="button"
        className="cf-film-btn cf-film-btn--primary"
        aria-label={playing ? `Pause ${name}` : `Play ${name}`}
        onClick={toggle}
      >
        {playing ? (
          <PauseIcon aria-hidden="true" className="size-4" />
        ) : (
          <PlayIcon aria-hidden="true" className="size-4" />
        )}
      </button>
      <button type="button" className="cf-film-btn" aria-label={`Replay ${name}`} onClick={replay}>
        <RotateCcwIcon aria-hidden="true" className="size-4" />
      </button>
      <input
        ref={rangeRef}
        type="range"
        className="cf-scrubber"
        aria-label={`${capitalise(name)} progress`}
        aria-valuetext={`0:00 of ${clock(duration)}`}
        min={0}
        max={STEPS}
        step={5}
        defaultValue={0}
        onChange={(event) => seek((Number(event.currentTarget.value) / STEPS) * duration)}
        onPointerDown={() => {
          resumeAfterDrag.current = playing
          pause()
        }}
        onPointerUp={() => {
          // Only resume when the drag did not end on the last frame.
          if (resumeAfterDrag.current && status === 'paused') play()
          resumeAfterDrag.current = false
        }}
        onPointerCancel={() => {
          resumeAfterDrag.current = false
        }}
      />
      <span ref={timeRef} className="cf-film-time" aria-hidden="true">
        {`0:00 / ${clock(duration)}`}
      </span>
    </div>
  )
}
