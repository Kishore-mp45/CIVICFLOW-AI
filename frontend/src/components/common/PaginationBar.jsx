import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from '@/components/ui/pagination'
import { pageWindow } from '@/utils/pagination'

/**
 * Page navigation for lists. Pages are numbered from 1.
 * Each link has a real address (`?page=n`), so it works with the keyboard and a
 * right-click, while a normal click changes the page without reloading.
 */
export function PaginationBar({ page, pageCount, onPageChange }) {
  if (pageCount <= 1) return null

  const go = (target) => (event) => {
    event.preventDefault()
    if (target >= 1 && target <= pageCount && target !== page) onPageChange(target)
  }

  return (
    <Pagination aria-label="Pages of results">
      <PaginationContent>
        <PaginationItem>
          <PaginationPrevious
            href={`?page=${page - 1}`}
            onClick={go(page - 1)}
            aria-disabled={page <= 1}
            className={page <= 1 ? 'pointer-events-none opacity-50' : undefined}
            tabIndex={page <= 1 ? -1 : undefined}
          />
        </PaginationItem>
        {pageWindow(page, pageCount).map((item) =>
          item.type === 'gap' ? (
            <PaginationItem key={item.key}>
              <PaginationEllipsis />
            </PaginationItem>
          ) : (
            <PaginationItem key={item.key}>
              <PaginationLink
                href={`?page=${item.number}`}
                onClick={go(item.number)}
                isActive={item.number === page}
                aria-label={`Page ${item.number}`}
              >
                {item.number}
              </PaginationLink>
            </PaginationItem>
          ),
        )}
        <PaginationItem>
          <PaginationNext
            href={`?page=${page + 1}`}
            onClick={go(page + 1)}
            aria-disabled={page >= pageCount}
            className={page >= pageCount ? 'pointer-events-none opacity-50' : undefined}
            tabIndex={page >= pageCount ? -1 : undefined}
          />
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  )
}
