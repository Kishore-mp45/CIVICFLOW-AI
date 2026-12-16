import { Outlet } from 'react-router-dom'

import { Brand } from './Brand'
import { SkipLink } from './SkipLink'

/** Frame for pages shown before sign in: a header, a centred content area and a footer. */
export function PublicLayout() {
  return (
    <div className="flex min-h-svh flex-col">
      <SkipLink />
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-5xl items-center px-4 py-2">
          <Brand />
        </div>
      </header>
      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-md flex-1 px-4 py-8 outline-none sm:py-12"
      >
        <Outlet />
      </main>
      <footer className="border-t bg-card">
        <p className="mx-auto max-w-5xl px-4 py-4 text-sm text-muted-foreground">
          CivicFlow AI turns complaints into trackable municipal work.
        </p>
      </footer>
    </div>
  )
}
