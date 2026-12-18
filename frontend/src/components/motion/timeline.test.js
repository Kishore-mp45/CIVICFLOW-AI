import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createTimeline } from './timeline'

/** Stands in for a CSS animation from `element.getAnimations()`. */
class FakeAnimation {
  constructor({ delay = 0, duration, name = 'cf-rise', target = null, endTime }) {
    this.animationName = name
    this.effect = {
      getComputedTiming: () => ({ endTime: endTime ?? delay + duration }),
      target,
    }
    this.currentTime = 0
    this.playState = 'running'
    this.pause = vi.fn(() => {
      this.playState = 'paused'
    })
    this.play = vi.fn(() => {
      this.playState = 'running'
    })
  }
}

function makeRoot(animations) {
  const root = document.createElement('div')
  root.getAnimations = () => animations
  return root
}

// Two effects: one ends at 600 ms, one starts at 1200 ms and ends at 2000 ms.
const film = () => [
  new FakeAnimation({ duration: 600 }),
  new FakeAnimation({ delay: 1200, duration: 800 }),
]

describe('createTimeline', () => {
  beforeEach(() => {
    Element.prototype.getAnimations = () => []
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    vi.stubGlobal('requestAnimationFrame', (callback) => setTimeout(() => callback(0), 16))
    vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))
  })

  afterEach(() => {
    delete Element.prototype.getAnimations
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('measures the longest animation and starts playing from the beginning', () => {
    const animations = film()
    const timeline = createTimeline()
    const root = makeRoot(animations)
    timeline.attach(root, { autoplay: true })

    expect(timeline.getSnapshot()).toEqual({ status: 'playing', duration: 2000 })
    expect(root.dataset.cfTimeline).toBe('playing')
    for (const animation of animations) {
      expect(animation.currentTime).toBe(0)
      expect(animation.play).toHaveBeenCalled()
    }
  })

  it('seeks every animation to the same moment, forwards and backwards', () => {
    const animations = film()
    const timeline = createTimeline()
    timeline.attach(makeRoot(animations), { autoplay: false })
    expect(timeline.getSnapshot().status).toBe('paused')

    timeline.seek(1500)
    expect(animations.map((a) => a.currentTime)).toEqual([1500, 1500])
    expect(timeline.getSnapshot().status).toBe('paused')

    timeline.seek(500) // backwards
    expect(animations.map((a) => a.currentTime)).toEqual([500, 500])

    timeline.seek(99999) // past the end holds the last frame
    expect(animations.map((a) => a.currentTime)).toEqual([2000, 2000])
    expect(timeline.getSnapshot().status).toBe('ended')

    timeline.seek(-10) // before the start
    expect(animations.map((a) => a.currentTime)).toEqual([0, 0])
    expect(timeline.getSnapshot().status).toBe('paused')
  })

  it('does not replay an animation that has already ended when playing from the middle', () => {
    const animations = film()
    const timeline = createTimeline()
    timeline.attach(makeRoot(animations), { autoplay: false })
    timeline.seek(1000)
    animations.forEach((a) => a.play.mockClear())

    timeline.play()

    expect(animations[0].play).not.toHaveBeenCalled() // ended at 600, would rewind if played
    expect(animations[1].play).toHaveBeenCalled()
    expect(animations.map((a) => a.currentTime)).toEqual([1000, 1000])
    expect(timeline.getSnapshot().status).toBe('playing')
  })

  it('reports each frame and finishes when the clock reaches the end', () => {
    const animations = film()
    const timeline = createTimeline()
    const frames = []
    timeline.onFrame((frame) => frames.push(frame))
    timeline.attach(makeRoot(animations), { autoplay: true })

    animations[1].currentTime = 1000
    vi.advanceTimersByTime(16)
    expect(frames.at(-1)).toEqual({ time: 1000, duration: 2000 })
    expect(timeline.getSnapshot().status).toBe('playing')

    animations[1].currentTime = 2000
    vi.advanceTimersByTime(16)
    expect(frames.at(-1)).toEqual({ time: 2000, duration: 2000 })
    expect(timeline.getSnapshot().status).toBe('ended')
  })

  it('pauses and stops reporting frames', () => {
    const animations = film()
    const timeline = createTimeline()
    const frames = vi.fn()
    timeline.attach(makeRoot(animations), { autoplay: true })
    timeline.onFrame(frames)

    animations[1].currentTime = 700
    timeline.pause()
    expect(timeline.getSnapshot().status).toBe('paused')
    expect(animations.every((a) => a.pause.mock.calls.length > 0)).toBe(true)
    // Every animation is pinned to the moment that was reported, so nothing drifts after pausing.
    expect(animations.map((a) => a.currentTime)).toEqual([700, 700])

    const callsAfterPause = frames.mock.calls.length
    animations[1].currentTime = 900
    vi.advanceTimersByTime(100)
    expect(frames.mock.calls.length).toBe(callsAfterPause)
  })

  it('toggles between playing and paused', () => {
    const timeline = createTimeline()
    timeline.attach(makeRoot(film()), { autoplay: true })

    timeline.toggle()
    expect(timeline.getSnapshot().status).toBe('paused')
    timeline.toggle()
    expect(timeline.getSnapshot().status).toBe('playing')
  })

  it('plays a finished film again from the beginning', () => {
    const animations = film()
    const timeline = createTimeline()
    timeline.attach(makeRoot(animations), { autoplay: false })
    timeline.seek(2000)
    expect(timeline.getSnapshot().status).toBe('ended')

    timeline.play()

    expect(animations.map((a) => a.currentTime)).toEqual([0, 0])
    expect(timeline.getSnapshot().status).toBe('playing')
  })

  it('replays from the start, even from the middle', () => {
    const animations = film()
    const timeline = createTimeline()
    timeline.attach(makeRoot(animations), { autoplay: false })
    timeline.seek(1500)

    timeline.replay()

    expect(animations.map((a) => a.currentTime)).toEqual([0, 0])
    expect(timeline.getSnapshot().status).toBe('playing')
  })

  it('leaves looping animations, transitions and ambient decoration alone', () => {
    const looping = new FakeAnimation({ duration: 500, endTime: Infinity })
    const transition = new FakeAnimation({ duration: 9000 })
    delete transition.animationName // CSS transitions have no animation name
    const ambient = new FakeAnimation({
      duration: 9000,
      target: { closest: (selector) => (selector === '[data-cf-ambient]' ? {} : null) },
    })
    const animations = [...film(), looping, transition, ambient]
    const timeline = createTimeline()
    timeline.attach(makeRoot(animations), { autoplay: false })
    timeline.seek(1000)

    expect(timeline.getSnapshot().duration).toBe(2000)
    expect(looping.currentTime).toBe(0)
    expect(transition.currentTime).toBe(0)
    expect(ambient.currentTime).toBe(0)
  })

  it('parks on the final frame with reduced motion, without playing anything', () => {
    const animations = film()
    const timeline = createTimeline()
    timeline.attach(makeRoot(animations), { reduced: true })

    expect(timeline.getSnapshot()).toEqual({ status: 'ended', duration: 2000 })
    expect(animations.map((a) => a.currentTime)).toEqual([2000, 2000])
    expect(animations.some((a) => a.play.mock.calls.length > 0)).toBe(false)
  })

  it('reports an empty film as ended with no duration', () => {
    const timeline = createTimeline()
    timeline.attach(makeRoot([]))
    expect(timeline.getSnapshot()).toEqual({ status: 'ended', duration: 0 })
  })

  it('does nothing, and does not throw, when the browser cannot drive animations', () => {
    delete Element.prototype.getAnimations
    const timeline = createTimeline()
    const root = document.createElement('div')

    timeline.attach(root)
    timeline.play()
    timeline.seek(500)
    timeline.replay()

    expect(timeline.getSnapshot().status).toBe('unsupported')
    expect(root.dataset.cfTimeline).toBe('unsupported')
  })

  it('notifies subscribers when its state changes, and stops after unsubscribe', () => {
    const timeline = createTimeline()
    const listener = vi.fn()
    const unsubscribe = timeline.subscribe(listener)
    timeline.attach(makeRoot(film()), { autoplay: true })
    expect(listener).toHaveBeenCalled()

    listener.mockClear()
    unsubscribe()
    timeline.pause()
    expect(listener).not.toHaveBeenCalled()
  })
})
