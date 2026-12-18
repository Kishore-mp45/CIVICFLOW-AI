import { Suspense, lazy } from 'react'
import { Outlet } from 'react-router-dom'

import { Brand } from './Brand'
import { SkipLink } from './SkipLink'

const SideCity = lazy(() => import('./SideCity'))

/** Frame for sign in, registration and similar pages: the city plate beside the form. */
export function PublicLayout() {
  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)]">
      <SkipLink />
      <header className="relative flex flex-col justify-between gap-6 overflow-hidden border-b border-foreground/20 bg-muted px-5 py-3 lg:border-r lg:border-b-0 lg:px-12 lg:py-10">
        <Brand />
        <div className="hidden lg:block">
          <p className="text-xs font-bold tracking-[0.16em] text-primary uppercase">
            Municipal grievance management
          </p>
          <p className="mt-4 max-w-lg font-heading text-5xl leading-[1.02] font-medium tracking-[-0.03em] text-balance">
            Every grievance has a <em className="text-primary">route to a fix.</em>
          </p>
          <p className="mt-4 max-w-md text-muted-foreground">
            Reported by a citizen, understood by AI, checked by people, fixed by a department.
          </p>
          <div
            aria-hidden="true"
            className="relative mt-8 max-w-xl overflow-hidden border-[1.5px] border-foreground bg-[#d9e8ea] shadow-[8px_8px_0_var(--ink)]"
          >
            <Suspense fallback={null}>
              <SideCity />
            </Suspense>
          </div>
        </div>
        <p className="hidden text-xs font-bold tracking-[0.16em] text-muted-foreground uppercase lg:block">
          Plate I. Illustration. Your portal shows the live city.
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
