import { CircleAlertIcon } from 'lucide-react'

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from '@/components/ui/empty'
import { Spinner } from '@/components/ui/spinner'

/** Shown while data loads. The text is visible, so it also works without the spinner. */
export function LoadingState({ label = 'Loading' }) {
  return (
    <div role="status" aria-live="polite" className="flex items-center justify-center gap-3 p-12">
      <Spinner aria-hidden="true" role="presentation" className="size-5" />
      <span className="text-muted-foreground">{label}…</span>
    </div>
  )
}

/** Shown when a list or page has nothing to display. Say what to do next. */
export function EmptyState({ title, description, action }) {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyTitle>{title}</EmptyTitle>
        {description ? <EmptyDescription>{description}</EmptyDescription> : null}
      </EmptyHeader>
      {action ? <EmptyContent>{action}</EmptyContent> : null}
    </Empty>
  )
}

/** Shown when loading failed. Says what happened, and offers a retry when one makes sense. */
export function ErrorState({ error, title = 'This could not be loaded', onRetry }) {
  return (
    <Alert variant="destructive" role="alert">
      <CircleAlertIcon aria-hidden="true" />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>{error?.message ?? 'Something went wrong. Please try again.'}</p>
        {error?.requestId ? (
          <p className="mt-1 text-xs">Reference for support: {error.requestId}</p>
        ) : null}
        {onRetry ? (
          <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        ) : null}
      </AlertDescription>
    </Alert>
  )
}
