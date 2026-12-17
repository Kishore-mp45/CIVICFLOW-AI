import { Outlet } from 'react-router-dom'

import { Brand } from './Brand'
import { SkipLink } from './SkipLink'

const STOPS = ['You report it', 'It is checked and prioritised', 'A department fixes it']

/** Frame for sign in, registration and similar pages: a story panel beside the form. */
export function PublicLayout() {
  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <SkipLink />
      <header className="street-grid flex flex-col justify-between gap-10 bg-ink px-5 py-3 text-ink-foreground lg:px-12 lg:py-10">
        <Brand />
        <div className="hidden lg:block">
          <p className="font-heading text-4xl leading-tight font-semibold text-balance">
            Every complaint has a route to a fix.
          </p>
          <ol className="mt-8 flex flex-col">
            {STOPS.map((stop, index) => (
              <li key={stop} className="relative flex gap-4 pb-6 last:pb-0">
                {index < STOPS.length - 1 ? (
                  <span
                    aria-hidden="true"
                    className="absolute top-5 left-[7px] h-full w-0.5 bg-white/20"
                  />
                ) : null}
                <span
                  aria-hidden="true"
                  className="relative mt-1 size-4 shrink-0 rounded-full border-4 border-signal bg-ink"
                />
                <span className="text-ink-muted">{stop}</span>
              </li>
            ))}
          </ol>
        </div>
        <p className="hidden text-sm text-ink-muted lg:block">
          CivicFlow AI turns complaints into trackable municipal work.
        </p>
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
