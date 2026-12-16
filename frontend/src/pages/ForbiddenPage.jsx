import { Link } from 'react-router-dom'

import { homePathFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { EmptyState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'

export default function ForbiddenPage() {
  usePageTitle('No access')
  const { user } = useAuth()
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl">You do not have access to this page</h1>
      <EmptyState
        title="This area is for a different role"
        description="If you think you should have access, ask an administrator."
        action={
          <Button asChild>
            <Link to={homePathFor(user.role)}>Go to my home page</Link>
          </Button>
        }
      />
    </div>
  )
}
