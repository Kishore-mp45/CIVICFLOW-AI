import { EmptyState } from '@/components/common/states'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

/**
 * A simple, accessible table.
 * `columns` is a list of { key, header, cell?(row), className? }.
 * It shows placeholder rows while loading and an empty state when there are no rows.
 * On phones each row is shown as a card, with the column name beside each value.
 */
export function DataTable({
  caption,
  columns,
  rows,
  getRowId,
  loading = false,
  emptyTitle = 'Nothing to show yet',
  emptyDescription,
  skeletonRows = 5,
}) {
  if (!loading && rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />
  }

  return (
    <div className="stack-table overflow-hidden rounded-2xl border bg-card shadow-card">
      <Table role="table" aria-busy={loading}>
        <TableCaption className="sr-only">{caption}</TableCaption>
        <TableHeader role="rowgroup">
          <TableRow role="row">
            {columns.map((column) => (
              <TableHead
                key={column.key}
                role="columnheader"
                scope="col"
                className={column.className}
              >
                {column.header}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody role="rowgroup">
          {loading
            ? Array.from({ length: skeletonRows }, (_, index) => (
                <TableRow role="row" key={`loading-${index}`}>
                  {columns.map((column) => (
                    <TableCell role="cell" key={column.key}>
                      <Skeleton className="h-5 w-full" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            : rows.map((row) => (
                <TableRow role="row" key={getRowId(row)}>
                  {columns.map((column) => (
                    <TableCell
                      role="cell"
                      key={column.key}
                      data-label={typeof column.header === 'string' ? column.header : undefined}
                      className={column.className}
                    >
                      {column.cell ? column.cell(row) : row[column.key]}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
        </TableBody>
      </Table>
    </div>
  )
}
