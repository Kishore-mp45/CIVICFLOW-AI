// With `globals: true` in vite.config.js, Testing Library cleans up after each test itself.
import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'

// Pages load on demand, which can take longer than the 1 second default on a busy machine.
configure({ asyncUtilTimeout: 4000 })

// jsdom does not implement a few browser features that Radix UI (used by the shadcn
// components) calls. These stubs only exist for tests.
Element.prototype.scrollIntoView ??= () => {}
Element.prototype.hasPointerCapture ??= () => false
Element.prototype.releasePointerCapture ??= () => {}
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
}

// Framer Motion's scroll-reveal (whileInView) needs IntersectionObserver, which jsdom lacks.
globalThis.IntersectionObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return []
  }
}
