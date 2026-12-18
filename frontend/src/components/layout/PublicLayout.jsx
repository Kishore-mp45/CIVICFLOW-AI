import { Outlet } from 'react-router-dom'

import { Brand } from './Brand'
import { SkipLink } from './SkipLink'

/** Frame for sign in, registration and similar pages: a street photograph beside the form. */
export function PublicLayout() {
  return (
    <div className="grid min-h-svh grid-rows-[auto_1fr] lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] lg:grid-rows-1">
      <SkipLink />
      <header className="relative flex flex-col justify-between gap-10 bg-ink px-5 py-3 text-ink-foreground lg:px-12 lg:py-10">
        <img
          src="/images/street.jpg"
          alt=""
          className="absolute inset-0 hidden size-full object-cover lg:block"
        />
        <span aria-hidden="true" className="absolute inset-0 hidden bg-ink/55 lg:block" />
        <Brand className="relative" />
        <div className="relative hidden max-w-lg lg:block">
          <p className="font-heading text-5xl leading-[1.04] font-semibold text-balance">
            Every complaint has a route to a fix.
          </p>
          <p className="mt-5 text-lg">
            You report it, it is checked and prioritised, and a department fixes it.
          </p>
        </div>
        <p className="relative hidden text-sm lg:block">
          Photograph:{' '}
          <a
            className="underline underline-offset-4"
            href="https://commons.wikimedia.org/wiki/File:Gyedong-gil_street_with_climbing_plants_at_golden_hour_in_Seoul_South_Korea.jpg"
          >
            Basile Morin
          </a>{' '}
          (CC BY-SA 4.0)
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
