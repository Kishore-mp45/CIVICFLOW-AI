import { useLayoutEffect } from 'react'
import { Outlet } from 'react-router-dom'

import '@/styles/workspace.css'

import { Brand } from './Brand'
import { SkipLink } from './SkipLink'

const ROUTE = [
  ['Report it', 'Send a photo, a voice note or a few words, and pin the place.'],
  [
    'It is checked',
    'Five AI agents read it, check it against the evidence and rate how serious it is.',
  ],
  ['A person confirms', 'Municipal staff review the result before any work is assigned.'],
  ['A department fixes it', 'You follow every step until it is closed.'],
]

/** Frame for sign in, registration and similar pages: the route a complaint takes, beside the form. */
export function PublicLayout() {
  // The same theme as the signed-in app (styles/workspace.css), so the two feel like one product.
  useLayoutEffect(() => {
    document.documentElement.classList.add('cf-ws')
    return () => document.documentElement.classList.remove('cf-ws')
  }, [])

  return (
    <div className="grid min-h-svh grid-rows-[auto_1fr] lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] lg:grid-rows-1">
      <SkipLink />
      <header className="flex flex-col justify-between gap-10 bg-ink px-5 py-3 text-ink-foreground lg:px-12 lg:py-10">
        <Brand className="text-ink-foreground" />
        <div className="hidden max-w-xl lg:block">
          <p className="font-heading text-5xl leading-[1.06] text-balance">
            Every complaint has a route to a fix.
          </p>
          <ol className="mt-10 border-t border-ink-foreground/15">
            {ROUTE.map(([title, text], index) => (
              <li
                key={title}
                className="grid grid-cols-[2.5rem_1fr] gap-x-2 border-b border-ink-foreground/15 py-4"
              >
                <span aria-hidden="true" className="font-heading text-xl text-signal tabular-nums">
                  {index + 1}
                </span>
                <div>
                  <p className="font-medium">{title}</p>
                  <p className="text-ink-muted">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
        <span aria-hidden="true" className="hidden lg:block" />
      </header>
      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto flex w-full max-w-md flex-col justify-center px-4 py-8 outline-none sm:py-12"
      >
        <Outlet />
      </main>
    </div>
  )
}
