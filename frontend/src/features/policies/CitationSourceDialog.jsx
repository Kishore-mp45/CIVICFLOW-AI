import { BookOpenIcon, FileTextIcon, LayersIcon } from 'lucide-react'
import { useEffect, useState } from 'react'

import { getCitationSource } from '@/api/policies'
import { ErrorState, LoadingState } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Separator } from '@/components/ui/separator'

function formatPageRange(pageStart, pageEnd) {
  if (pageStart != null && pageEnd != null) {
    return pageStart === pageEnd ? `Page ${pageStart}` : `Pages ${pageStart}–${pageEnd}`
  }
  if (pageStart != null) return `Page ${pageStart}`
  if (pageEnd != null) return `Page ${pageEnd}`
  return null
}

/**
 * Reusable dialog that fetches and displays the full cited passage and source metadata
 * for a policy chunk ID.
 */
export function CitationSourceDialog({ open, onOpenChange, chunkId }) {
  const isOpen = open ?? chunkId != null
  const [retryCount, setRetryCount] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const requestKey = isOpen && chunkId != null ? `${chunkId}:${retryCount}` : null

  useEffect(() => {
    if (!requestKey) return undefined
    let active = true
    getCitationSource(chunkId)
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [chunkId, requestKey])

  const loading = Boolean(requestKey) && result.key !== requestKey
  const citation = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null

  const documentTitle = citation?.document_title ?? citation?.title ?? 'Policy citation source'
  const pageRange = citation ? formatPageRange(citation.page_start, citation.page_end) : null
  const passageText = citation?.text ?? citation?.passage ?? citation?.content ?? ''

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 pr-8 text-lg">
            <BookOpenIcon aria-hidden="true" className="size-5 shrink-0 text-primary" />
            <span className="min-w-0 break-words">
              {loading ? 'Loading citation source…' : documentTitle}
            </span>
          </DialogTitle>
          <DialogDescription>
            {citation
              ? 'Full passage from the indexed municipal policy document.'
              : 'Source excerpt and document metadata for this citation.'}
          </DialogDescription>
        </DialogHeader>

        {loading ? <LoadingState label="Loading citation" /> : null}

        {!loading && error ? (
          <ErrorState
            error={error}
            title="Citation could not be loaded"
            onRetry={() => setRetryCount((count) => count + 1)}
          />
        ) : null}

        {!loading && !error && citation ? (
          <div className="flex min-h-0 flex-col gap-4">
            <div className="flex flex-wrap items-center gap-2">
              {citation.version_label ? (
                <Badge variant="secondary">Version {citation.version_label}</Badge>
              ) : null}
              {pageRange ? <Badge variant="outline">{pageRange}</Badge> : null}
              {citation.section ? (
                <Badge variant="outline">
                  <FileTextIcon aria-hidden="true" data-icon="inline-start" />
                  {citation.section}
                </Badge>
              ) : null}
            </div>

            {citation.heading_path ? (
              <div className="flex items-start gap-2 text-sm text-muted-foreground">
                <LayersIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                <p className="min-w-0 break-words">{citation.heading_path}</p>
              </div>
            ) : null}

            <Separator />

            <div
              aria-label="Cited passage"
              className="max-h-[45vh] overflow-y-auto rounded-lg border bg-muted/40 p-4 text-sm leading-relaxed whitespace-pre-wrap wrap-anywhere text-foreground"
            >
              {passageText || 'No passage text available.'}
            </div>
          </div>
        ) : null}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange?.(false)}>
            Close
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
