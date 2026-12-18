import { ArrowUpRightIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

/** The start page of a staff, officer or admin portal: one row for each tool. */
export function PortalHome({ title, intro, tools }) {
  return (
    <div className="flex flex-col gap-10">
      <div>
        <h1>{title}</h1>
        <p className="mt-3 max-w-2xl text-lg text-muted-foreground">{intro}</p>
      </div>

      <ul className="border-t border-input/60">
        {tools.map(({ key, title: name, description, to, cta, icon: Icon }) => (
          <li
            key={key}
            className="group relative grid gap-x-6 gap-y-2 border-b px-2 py-6 transition-colors hover:bg-paper-2 md:grid-cols-[2.5rem_14rem_minmax(0,1fr)_auto] md:items-center"
          >
            <Icon aria-hidden="true" className="size-6 text-primary" />
            <h2 className="text-2xl">{name}</h2>
            <p className="text-muted-foreground">{description}</p>
            {/* The link's box covers the row, so the whole row can be clicked. */}
            <Link
              to={to}
              className="flex min-h-11 items-center gap-1.5 font-semibold text-primary after:absolute after:inset-0"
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
