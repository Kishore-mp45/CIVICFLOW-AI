import { Link } from 'react-router-dom'

import { EmptyState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'

export default function NotFoundPage() {
  usePageTitle('Page not found')
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl">Page not found</h1>
      <EmptyState
        title="That page does not exist"
        description="The address may be wrong, or the page may have moved."
        action={
          <Button asChild>
            <Link to="/">Go to the start page</Link>
          </Button>
        }
      />
    </div>
  )
}
