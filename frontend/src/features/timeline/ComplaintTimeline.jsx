import { FileIcon, LockIcon } from 'lucide-react'

import { StatusBadge } from '@/components/common/StatusBadge'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { fileUrl } from '@/api/complaints'
import { formatDateTime } from '@/utils/format'
import { timeAgo } from '@/utils/notifications'
import { formatSize } from '@/utils/uploadLimits'
import { attachmentsByEvent, describeActor, describeEvent } from '@/utils/timeline'
import { TONE_CLASSES } from '@/utils/tones'

/**
 * The complaint's history, oldest first, from the events the API returns. Every entry shows
 * what happened, when, who was responsible, any remark, and the files that belong with it.
 * `events` is what `GET /complaints/{id}/timeline` returns; `files` is the complaint's files.
 */
export function ComplaintTimeline({ events, files = [] }) {
  if (!events.length) {
    return <p className="text-sm text-muted-foreground">No updates have been recorded yet.</p>
  }
  const attachments = attachmentsByEvent(events, files)

  return (
    <ol aria-label="Complaint timeline" className="flex flex-col">
      {events.map((event, index) => {
        const meta = describeEvent(event)
        const Icon = meta.icon
        const actor = describeActor(event)
        const latest = index === events.length - 1
        const internal = event.visibility === 'internal'
        const eventFiles = attachments.get(event.id) ?? []
        const ago = timeAgo(event.created_at)

        return (
          <li
            key={event.id}
            aria-current={latest ? 'step' : undefined}
            className="relative flex gap-3 pb-6 last:pb-0"
          >
            {!latest ? (
              <span
                aria-hidden="true"
                className="absolute top-9 bottom-0 left-4 w-0.5 -translate-x-1/2 bg-border"
              />
            ) : null}
            <span
              aria-hidden="true"
              className={cn(
                'relative flex size-8 shrink-0 items-center justify-center rounded-full',
                TONE_CLASSES[meta.tone],
                latest && 'ring-2 ring-primary ring-offset-2 ring-offset-card',
              )}
            >
              <Icon className="size-4" />
            </span>

            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-heading text-base font-semibold">{meta.title}</h3>
                {meta.status ? <StatusBadge status={meta.status} /> : null}
                {latest ? <Badge variant="outline">Latest</Badge> : null}
                {internal ? (
                  <Badge variant="secondary">
                    <LockIcon aria-hidden="true" data-icon="inline-start" />
                    Internal
                  </Badge>
                ) : null}
              </div>

              {event.message ? (
                <p className="text-sm break-words whitespace-pre-wrap">{event.message}</p>
              ) : null}

              <p className="text-sm text-muted-foreground">
                <time dateTime={event.created_at} title={formatDateTime(event.created_at)}>
                  {formatDateTime(event.created_at)}
                  {ago ? ` (${ago})` : ''}
                </time>
                {actor ? <span> · {actor}</span> : null}
              </p>

              {eventFiles.length > 0 ? (
                <ul aria-label="Attachments" className="mt-1 flex flex-col gap-1">
                  {eventFiles.map((file) => (
                    <li key={file.id}>
                      <a
                        href={fileUrl(file.id)}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-2 text-sm text-primary underline underline-offset-4"
                      >
                        <FileIcon aria-hidden="true" className="size-4 shrink-0" />
                        <span className="break-all">{file.original_name}</span>
                        <span className="text-muted-foreground no-underline">
                          ({formatSize(file.size_bytes)})
                        </span>
                      </a>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
