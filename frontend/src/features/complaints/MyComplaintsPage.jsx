import { PlusIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { listComplaints } from '@/api/complaints'
import { DataTable } from '@/components/common/DataTable'
import { PaginationBar } from '@/components/common/PaginationBar'
import { StatusBadge } from '@/components/common/StatusBadge'
import { ErrorState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'
import { formatDateTime } from '@/utils/format'

const PAGE_SIZE = 20

export default function MyComplaintsPage() {
  usePageTitle('My complaints')
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let current = true
    listComplaints({ page, pageSize: PAGE_SIZE })
      .then((result) => current && (setData(result), setError(null)))
      .catch((err) => current && setError(err))
    return () => {
      current = false
    }
  }, [page])

  const columns = [
    {
      key: 'reference',
      header: 'Reference',
      cell: (c) => (
        <Link
          className="font-medium text-primary underline underline-offset-4"
          to={`/citizen/complaints/${c.id}`}
        >
          {c.reference}
        </Link>
      ),
    },
    {
      key: 'description',
      header: 'Problem',
      cell: (c) => (
        <span className="line-clamp-2 max-w-md wrap-anywhere">
          {c.description || 'Sent with files only'}
        </span>
      ),
    },
    { key: 'status', header: 'Status', cell: (c) => <StatusBadge status={c.status} /> },
    {
      key: 'created_at',
      header: 'Sent',
      cell: (c) => <span className="whitespace-nowrap">{formatDateTime(c.created_at)}</span>,
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h1 className="text-2xl">My complaints</h1>
          <p className="max-w-2xl text-muted-foreground">
            Every problem you have reported, with where it stands now. Open one to see its full
            timeline.
          </p>
        </div>
        <Button asChild>
          <Link to="/citizen/new">
            <PlusIcon aria-hidden="true" data-icon="inline-start" />
            Report a problem
          </Link>
        </Button>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => setParams({ page: String(page) })} />
      ) : (
        <>
          {data ? (
            <p className="-mb-3 text-sm text-muted-foreground" aria-live="polite">
              <span className="font-medium text-foreground tabular-nums">{data.total}</span>{' '}
              {data.total === 1 ? 'complaint' : 'complaints'}
            </p>
          ) : null}
          <DataTable
            caption="Your complaints"
            columns={columns}
            rows={data?.items ?? []}
            getRowId={(c) => c.id}
            loading={data === null}
            emptyTitle="You have not reported anything yet"
            emptyDescription="Use Report a problem to send your first complaint."
          />
          {data ? (
            <PaginationBar
              page={page}
              pageCount={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
              onPageChange={(next) => setParams({ page: String(next) })}
            />
          ) : null}
        </>
      )}
    </div>
  )
}
