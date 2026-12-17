import { ArrowUpRightIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

/** The start page of a staff, officer or admin portal: one tile for each tool. */
export function PortalHome({ title, intro, tools }) {
  return (
    <div className="flex flex-col gap-6">
      <div className="street-grid overflow-hidden rounded-3xl bg-ink p-6 text-ink-foreground sm:p-8">
        <span aria-hidden="true" className="mb-4 block h-1.5 w-14 rounded-full bg-signal" />
        <h1>{title}</h1>
        <p className="mt-2 max-w-2xl text-ink-muted">{intro}</p>
      </div>

      <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {tools.map(({ key, title: name, description, to, cta, icon: Icon }) => (
          <li
            key={key}
            className="group relative flex flex-col gap-3 rounded-2xl border bg-card p-5 shadow-card transition-[box-shadow,translate] duration-200 focus-within:shadow-lift hover:-translate-y-0.5 hover:shadow-lift"
          >
            <span className="flex size-11 items-center justify-center rounded-xl bg-secondary text-secondary-foreground">
              <Icon aria-hidden="true" className="size-5.5" />
            </span>
            <h2 className="text-lg">{name}</h2>
            <p className="text-sm text-muted-foreground">{description}</p>
            {/* The link's box covers the tile, so the whole tile can be clicked. */}
            <Link
              to={to}
              className="mt-auto flex min-h-11 items-center gap-1 font-semibold text-primary after:absolute after:inset-0"
            >
              {cta}
              <ArrowUpRightIcon
                aria-hidden="true"
                className="size-4 transition-transform group-hover:translate-x-0.5"
              />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
