import { EmptyState } from '@/components/common/states'
import { usePageTitle } from '@/hooks/usePageTitle'

/** Temporary home page for a portal whose features are built in later phases. */
export function PortalPlaceholder({ title, description }) {
  usePageTitle(title)
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl">{title}</h1>
      <EmptyState title="Nothing here yet" description={description} />
    </div>
  )
}
