/**
 * One shared clock for the CSS animations inside an element, built on the browser's own Web
 * Animations API (`element.getAnimations()`). No library.
 *
 * Every effect is a normal CSS keyframe animation with its own delay. This controller finds them
 * all, keeps them paused, and moves them to the same moment in time, so the whole sequence can be
 * played, paused, replayed and scrubbed forwards or backwards.
 *
 * - While playing, the browser runs the animations itself (smooth, off the main thread). This code
 *   only reads the clock once per frame to report progress.
 * - Seeking sets every animation to the same `currentTime`. A moment past an animation's end holds
 *   its final frame, a moment before its start holds its first, so any position is exact.
 * - Animations that loop forever, and anything inside `[data-cf-ambient]`, are left alone.
 *
 * It has no React in it, so it can be tested directly. `useTimeline` wraps it for components.
 */

export const supportsTimeline = () =>
  typeof Element !== 'undefined' && typeof Element.prototype.getAnimations === 'function'

function collectAnimations(root) {
  return root.getAnimations({ subtree: true }).filter((animation) => {
    // CSS transitions have no `animationName`; they are not part of the film.
    if (!('animationName' in animation)) return false
    const endTime = animation.effect?.getComputedTiming?.().endTime
    if (!Number.isFinite(endTime)) return false
    return !animation.effect.target?.closest?.('[data-cf-ambient]')
  })
}

export function createTimeline() {
  let root = null
  let animations = []
  let driver = null // the animation that ends last; its clock is the film's clock
  let duration = 0
  let frame = 0
  let snapshot = { status: supportsTimeline() ? 'idle' : 'unsupported', duration: 0 }
  const stateListeners = new Set()
  const frameListeners = new Set()

  const endOf = (animation) => animation.effect.getComputedTiming().endTime

  function setSnapshot(status, nextDuration = snapshot.duration) {
    if (root) root.dataset.cfTimeline = status
    if (snapshot.status === status && snapshot.duration === nextDuration) return
    snapshot = { status, duration: nextDuration }
    stateListeners.forEach((listener) => listener())
  }

  function refresh() {
    animations = root && supportsTimeline() ? collectAnimations(root) : []
    duration = 0
    driver = null
    for (const animation of animations) {
      const end = endOf(animation)
      if (end > duration) {
        duration = end
        driver = animation
      }
    }
  }

  const now = () => (driver ? Number(driver.currentTime) || 0 : 0)
  const emit = (time) => frameListeners.forEach((listener) => listener({ time, duration }))

  function stopLoop() {
    if (frame) cancelAnimationFrame(frame)
    frame = 0
  }

  function finish() {
    stopLoop()
    emit(duration)
    setSnapshot('ended')
  }

  function tick() {
    frame = 0
    const time = now()
    emit(time)
    if (time >= duration - 1 || driver?.playState === 'finished') {
      finish()
      return
    }
    frame = requestAnimationFrame(tick)
  }

  function seek(ms) {
    if (!root) return
    refresh()
    if (!animations.length) return
    const time = Math.min(duration, Math.max(0, Number(ms) || 0))
    stopLoop()
    for (const animation of animations) {
      animation.pause()
      animation.currentTime = time
    }
    emit(time)
    setSnapshot(time >= duration ? 'ended' : 'paused', duration)
  }

  function play() {
    if (!root) return
    refresh()
    if (!animations.length) return
    let time = now()
    if (time >= duration - 1) time = 0 // playing a finished film starts it again
    for (const animation of animations) {
      animation.pause()
      animation.currentTime = time
    }
    // An animation that has already ended would rewind to its start if played, so leave it holding
    // its final frame. The rest all start together on the same frame.
    for (const animation of animations) {
      if (time < endOf(animation)) animation.play()
    }
    setSnapshot('playing', duration)
    emit(time)
    stopLoop()
    frame = requestAnimationFrame(tick)
  }

  function pause() {
    if (snapshot.status !== 'playing') return
    const time = now()
    stopLoop()
    // pause() alone takes effect at the next frame, so the picture could drift a little past the
    // time shown on the scrubber. Setting the time too freezes every animation at exactly `time`.
    for (const animation of animations) {
      animation.pause()
      animation.currentTime = time
    }
    emit(time)
    setSnapshot('paused')
  }

  function toggle() {
    if (snapshot.status === 'playing') pause()
    else play()
  }

  function replay() {
    seek(0)
    play()
  }

  function attach(element, { autoplay = true, reduced = false } = {}) {
    root = element
    if (!root) return
    if (!supportsTimeline()) {
      setSnapshot('unsupported', 0)
      return
    }
    refresh()
    if (!animations.length) {
      setSnapshot('ended', 0)
      return
    }
    setSnapshot('idle', duration)
    if (reduced) seek(duration)
    else if (autoplay) {
      seek(0)
      play()
    } else seek(0)
  }

  function detach() {
    stopLoop()
    root = null
    animations = []
    driver = null
  }

  return {
    attach,
    detach,
    play,
    pause,
    toggle,
    replay,
    seek,
    getSnapshot: () => snapshot,
    subscribe(listener) {
      stateListeners.add(listener)
      return () => stateListeners.delete(listener)
    },
    onFrame(listener) {
      frameListeners.add(listener)
      return () => frameListeners.delete(listener)
    },
  }
}
