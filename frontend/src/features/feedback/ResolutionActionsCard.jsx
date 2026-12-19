import { CheckCircle2Icon, CircleAlertIcon, FileIcon, RotateCcwIcon, StarIcon } from 'lucide-react'
import { useEffect, useId, useState } from 'react'

import { fileUrl } from '@/api/complaints'
import { closeComplaint, getFeedback, reopenComplaint, submitFeedback } from '@/api/workOrders'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { Separator } from '@/components/ui/separator'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { formatSize } from '@/utils/uploadLimits'
import { collectErrors, validateRequired } from '@/utils/validation'

const STAR_VALUES = [1, 2, 3, 4, 5]
const STAR_STEPS = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }

/** The star an arrow, Home or End key moves to, wrapping at the ends; null for other keys. */
function nextStarForKey(key, fromStar) {
  if (key === 'Home') return 1
  if (key === 'End') return STAR_VALUES.length
  const step = STAR_STEPS[key]
  if (!step) return null
  const count = STAR_VALUES.length
  return ((fromStar - 1 + step + count) % count) + 1
}

function findTimelineResolutionNote(timeline) {
  if (!Array.isArray(timeline) || timeline.length === 0) return null
  for (let i = timeline.length - 1; i >= 0; i -= 1) {
    const event = timeline[i]
    if (event?.event_type === 'resolution' && event.message) {
      return event.message
    }
  }
  for (let i = timeline.length - 1; i >= 0; i -= 1) {
    const event = timeline[i]
    if (event?.to_status === 'RESOLVED' && event.message) {
      return event.message
    }
  }
  return null
}

function StarRatingDisplay({ rating }) {
  const numeric = Number(rating) || 0
  return (
    <div className="flex items-center gap-1" aria-label={`Rated ${numeric} out of 5 stars`}>
      {STAR_VALUES.map((star) => (
        <StarIcon
          key={star}
          aria-hidden="true"
          className={cn(
            'size-5',
            star <= numeric ? 'fill-saffron text-saffron' : 'text-muted-foreground/40',
          )}
        />
      ))}
      <span className="ml-2 text-sm font-medium">{numeric} / 5</span>
    </div>
  )
}

/**
 * Resolution confirmation, reopen request, and 1-5 star feedback card for RESOLVED and CLOSED
 * complaints.
 * A reopen request moves the complaint out of RESOLVED, so this card disappears. Its
 * confirmation therefore goes to `onNotice`, for the page to show, when that is given.
 */
export function ResolutionActionsCard({ complaint, timeline = [], onUpdated, onNotice }) {
  const closeNoteId = useId()
  const reopenReasonId = useId()
  const commentId = useId()

  const [closeNote, setCloseNote] = useState('')
  const [closing, setClosing] = useState(false)
  const [closeError, setCloseError] = useState(null)

  const [reopenReason, setReopenReason] = useState('')
  const [reopenErrors, setReopenErrors] = useState({})
  const [reopenError, setReopenError] = useState(null)
  const [reopening, setReopening] = useState(false)

  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [feedbackErrors, setFeedbackErrors] = useState({})
  const [feedbackError, setFeedbackError] = useState(null)
  const [submittingFeedback, setSubmittingFeedback] = useState(false)
  const [submittedFeedback, setSubmittedFeedback] = useState(null)
  const [loadedFeedback, setLoadedFeedback] = useState({ key: null, data: null })
  const [alreadyRatedNotice, setAlreadyRatedNotice] = useState(false)

  const [statusNotice, setStatusNotice] = useState(null)

  const shouldFetchFeedback =
    Boolean(complaint) &&
    (complaint.status === 'RESOLVED' || complaint.status === 'CLOSED') &&
    complaint.feedback === undefined &&
    submittedFeedback === null
  const feedbackKey = shouldFetchFeedback ? `${complaint.id}:${complaint.status}` : null

  useEffect(() => {
    if (!feedbackKey) return undefined
    let active = true
    getFeedback(complaint.id)
      .then((data) => {
        if (active) setLoadedFeedback({ key: feedbackKey, data: data ?? null })
      })
      .catch(() => {
        // Gracefully fall back to the rating form if feedback lookup fails.
      })
    return () => {
      active = false
    }
  }, [complaint?.id, feedbackKey])

  if (!complaint || (complaint.status !== 'RESOLVED' && complaint.status !== 'CLOSED')) {
    return null
  }

  const isResolved = complaint.status === 'RESOLVED'
  const completionFiles = (complaint.files ?? []).filter(
    (file) => file.purpose === 'completion_evidence',
  )
  const resolutionSummary =
    complaint.resolution_summary ??
    complaint.resolution_note ??
    complaint.work_order?.resolution_note ??
    findTimelineResolutionNote(timeline)

  const existingFeedback =
    submittedFeedback ??
    complaint.feedback ??
    (loadedFeedback.key === feedbackKey ? loadedFeedback.data : null)

  async function handleClose(event) {
    event.preventDefault()
    setCloseError(null)
    setStatusNotice(null)
    setClosing(true)
    try {
      await closeComplaint(complaint.id, { note: closeNote })
      setCloseNote('')
      // Messages about the forms that close removes must not stay behind.
      setReopenErrors({})
      setReopenError(null)
      setFeedbackErrors({})
      setFeedbackError(null)
      setStatusNotice('Thank you. Your complaint has been confirmed and closed.')
      await onUpdated?.()
    } catch (err) {
      setCloseError(err.message || 'Could not close this complaint. Please try again.')
    } finally {
      setClosing(false)
    }
  }

  async function handleReopen(event) {
    event.preventDefault()
    setReopenError(null)
    setStatusNotice(null)
    const nextErrors = collectErrors({
      reason: validateRequired(
        reopenReason,
        'Enter a reason explaining why the issue is not resolved.',
      ),
    })
    setReopenErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setReopening(true)
    try {
      await reopenComplaint(complaint.id, { reason: reopenReason.trim() })
      setReopenReason('')
      setReopenErrors({})
      const notice = 'Your request to reopen has been sent to municipal staff for review.'
      if (onNotice) onNotice(notice)
      else setStatusNotice(notice)
      await onUpdated?.()
    } catch (err) {
      const fields = err.fields ?? {}
      if (fields.reason) {
        setReopenErrors({ reason: fields.reason })
      } else {
        setReopenError(err.message || 'Could not submit reopening request. Please try again.')
      }
    } finally {
      setReopening(false)
    }
  }

  function selectRating(star) {
    setRating(star)
    setFeedbackErrors((prev) => ({ ...prev, rating: undefined }))
  }

  // A radio group moves with the arrow keys (WAI-ARIA radio group pattern): only one star is
  // in the tab order, and arrows choose and focus the next star.
  function handleStarKeyDown(event) {
    const fromStar = Number(event.target.closest('[data-star]')?.dataset.star) || rating || 1
    const next = nextStarForKey(event.key, fromStar)
    if (next === null) return
    event.preventDefault()
    selectRating(next)
    event.currentTarget.querySelector(`[data-star="${next}"]`)?.focus()
  }

  async function handleFeedbackSubmit(event) {
    event.preventDefault()
    setFeedbackError(null)
    const nextErrors = {}
    if (!rating || rating < 1 || rating > 5) {
      nextErrors.rating = 'Select a rating from 1 to 5 stars.'
    }
    setFeedbackErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setSubmittingFeedback(true)
    try {
      const saved = await submitFeedback(complaint.id, {
        rating,
        comment: comment.trim() || undefined,
      })
      setSubmittedFeedback(
        saved ?? {
          rating,
          comment: comment.trim() || null,
          created_at: new Date().toISOString(),
        },
      )
      setComment('')
      setFeedbackErrors({})
      await onUpdated?.()
    } catch (err) {
      if (err.status === 409) {
        setAlreadyRatedNotice(true)
        await onUpdated?.()
        return
      }
      const fields = err.fields ?? {}
      setFeedbackErrors(collectErrors({ rating: fields.rating, comment: fields.comment }))
      if (!fields.rating && !fields.comment) {
        setFeedbackError(err.message || 'Could not submit feedback. Please try again.')
      }
    } finally {
      setSubmittingFeedback(false)
    }
  }

  return (
    <Card aria-labelledby="resolution-actions-heading">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle id="resolution-actions-heading" className="flex items-center gap-2 text-lg">
            <CheckCircle2Icon aria-hidden="true" className="size-5 shrink-0 text-primary" />
            {isResolved ? 'Resolution & confirmation' : 'Resolution & feedback'}
          </CardTitle>
          <Badge variant="secondary">{isResolved ? 'Action requested' : 'Closed'}</Badge>
        </div>
        <CardDescription>
          {isResolved
            ? 'Review the completed work below. Confirm and close the complaint, or request reopening if the issue remains unresolved.'
            : 'Review the completed work and share your feedback on how this complaint was handled.'}
        </CardDescription>
      </CardHeader>

      <CardContent className="flex flex-col gap-5">
        {statusNotice ? (
          <Alert variant="success" role="status">
            <CheckCircle2Icon aria-hidden="true" />
            <AlertDescription>{statusNotice}</AlertDescription>
          </Alert>
        ) : null}

        {resolutionSummary || completionFiles.length > 0 ? (
          <div className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-4">
            <h3 className="text-sm font-semibold">Resolution summary</h3>
            {resolutionSummary ? (
              <p className="text-sm whitespace-pre-wrap wrap-anywhere">{resolutionSummary}</p>
            ) : null}
            {completionFiles.length > 0 ? (
              <div className="flex flex-col gap-2">
                <p className="text-xs font-medium text-muted-foreground">Completion evidence</p>
                <ul className="grid gap-3 sm:grid-cols-2">
                  {completionFiles.map((file) =>
                    file.media_kind === 'image' ? (
                      <li key={file.id} className="overflow-hidden rounded-md border bg-background">
                        <a
                          href={fileUrl(file.id)}
                          target="_blank"
                          rel="noreferrer"
                          className="block"
                        >
                          <img
                            src={fileUrl(file.id)}
                            alt={file.original_name}
                            className="h-36 w-full object-cover"
                          />
                          <div className="flex items-center justify-between gap-2 border-t px-3 py-1.5 text-xs">
                            <span className="truncate font-medium text-primary underline underline-offset-4">
                              {file.original_name}
                            </span>
                            <span className="shrink-0 text-muted-foreground">
                              {formatSize(file.size_bytes)}
                            </span>
                          </div>
                        </a>
                      </li>
                    ) : (
                      <li key={file.id} className="rounded-md border bg-background p-2.5 text-sm">
                        <a
                          className="inline-flex items-center gap-2 font-medium text-primary underline underline-offset-4"
                          href={fileUrl(file.id)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <FileIcon aria-hidden="true" className="size-4 shrink-0" />
                          {file.original_name}
                        </a>
                      </li>
                    ),
                  )}
                </ul>
              </div>
            ) : null}
          </div>
        ) : null}

        {isResolved ? (
          <>
            <form onSubmit={handleClose} noValidate className="flex flex-col gap-3">
              <h3 className="text-sm font-semibold">Confirm resolution</h3>
              {closeError ? (
                <Alert variant="danger" role="alert">
                  <CircleAlertIcon aria-hidden="true" />
                  <AlertDescription>{closeError}</AlertDescription>
                </Alert>
              ) : null}
              <Field>
                <FieldLabel htmlFor={closeNoteId}>Closing note (optional)</FieldLabel>
                <Textarea
                  id={closeNoteId}
                  name="close_note"
                  rows={2}
                  maxLength={2000}
                  value={closeNote}
                  disabled={closing}
                  onChange={(event) => setCloseNote(event.target.value)}
                  placeholder="Optional note confirming the issue has been resolved..."
                />
              </Field>
              <div>
                <Button type="submit" disabled={closing}>
                  {closing ? (
                    <Spinner aria-hidden="true" role="presentation" />
                  ) : (
                    <CheckCircle2Icon aria-hidden="true" data-icon="inline-start" />
                  )}
                  {closing ? 'Closing…' : 'Confirm & Close'}
                </Button>
              </div>
            </form>

            <Separator />

            <form onSubmit={handleReopen} noValidate className="flex flex-col gap-3">
              <h3 className="text-sm font-semibold">Issue not resolved? Request reopening</h3>
              {reopenError ? (
                <Alert variant="danger" role="alert">
                  <CircleAlertIcon aria-hidden="true" />
                  <AlertDescription>{reopenError}</AlertDescription>
                </Alert>
              ) : null}
              <Field data-invalid={reopenErrors.reason ? true : undefined}>
                <FieldLabel htmlFor={reopenReasonId}>Reason for reopening (required)</FieldLabel>
                <Textarea
                  id={reopenReasonId}
                  name="reopen_reason"
                  rows={3}
                  maxLength={2000}
                  value={reopenReason}
                  disabled={reopening}
                  onChange={(event) => {
                    setReopenReason(event.target.value)
                    setReopenErrors((prev) => ({ ...prev, reason: undefined }))
                  }}
                  placeholder="Describe what is still unresolved or needs follow-up..."
                  aria-invalid={reopenErrors.reason ? true : undefined}
                  required
                />
                {reopenErrors.reason ? <FieldError>{reopenErrors.reason}</FieldError> : null}
              </Field>
              <div>
                <Button type="submit" variant="outline" disabled={reopening}>
                  {reopening ? (
                    <Spinner aria-hidden="true" role="presentation" />
                  ) : (
                    <RotateCcwIcon aria-hidden="true" data-icon="inline-start" />
                  )}
                  {reopening ? 'Sending request…' : 'Request Reopening'}
                </Button>
              </div>
            </form>

            <Separator />
          </>
        ) : null}

        <div className="flex flex-col gap-3">
          <h3 className="text-sm font-semibold">Your feedback</h3>
          {existingFeedback ? (
            <div className="flex flex-col gap-2 rounded-lg border bg-muted/20 p-4 text-sm">
              <StarRatingDisplay rating={existingFeedback.rating} />
              {existingFeedback.comment ? (
                <p className="whitespace-pre-wrap wrap-anywhere">{existingFeedback.comment}</p>
              ) : null}
              {existingFeedback.created_at ? (
                <p className="text-xs text-muted-foreground">
                  Submitted {formatDateTime(existingFeedback.created_at)}
                </p>
              ) : null}
            </div>
          ) : alreadyRatedNotice ? (
            <Alert variant="info" role="status">
              <AlertTitle>Feedback recorded</AlertTitle>
              <AlertDescription>
                Thank you. Feedback has already been submitted for this complaint.
              </AlertDescription>
            </Alert>
          ) : (
            <form onSubmit={handleFeedbackSubmit} noValidate className="flex flex-col gap-4">
              {feedbackError ? (
                <Alert variant="danger" role="alert">
                  <CircleAlertIcon aria-hidden="true" />
                  <AlertDescription>{feedbackError}</AlertDescription>
                </Alert>
              ) : null}

              <Field data-invalid={feedbackErrors.rating ? true : undefined}>
                <FieldLabel>Rate the resolution (1–5 stars)</FieldLabel>
                <div
                  role="radiogroup"
                  aria-label="Rating from 1 to 5 stars"
                  aria-invalid={feedbackErrors.rating ? true : undefined}
                  className="flex flex-wrap items-center gap-2"
                  onKeyDown={handleStarKeyDown}
                >
                  {STAR_VALUES.map((star) => {
                    const selected = rating === star
                    const filled = star <= rating
                    return (
                      <Button
                        key={star}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        aria-label={`${star} ${star === 1 ? 'star' : 'stars'}`}
                        data-star={star}
                        tabIndex={star === (rating || 1) ? 0 : -1}
                        variant={selected ? 'secondary' : 'outline'}
                        size="sm"
                        disabled={submittingFeedback}
                        onClick={() => selectRating(star)}
                      >
                        <StarIcon
                          aria-hidden="true"
                          className={cn(
                            'size-4',
                            filled ? 'fill-saffron text-saffron' : 'text-muted-foreground',
                          )}
                        />
                        <span>{star}</span>
                      </Button>
                    )
                  })}
                </div>
                <FieldDescription>1 = Very dissatisfied, 5 = Very satisfied</FieldDescription>
                {feedbackErrors.rating ? <FieldError>{feedbackErrors.rating}</FieldError> : null}
              </Field>

              <Field data-invalid={feedbackErrors.comment ? true : undefined}>
                <FieldLabel htmlFor={commentId}>Comment (optional)</FieldLabel>
                <Textarea
                  id={commentId}
                  name="feedback_comment"
                  rows={3}
                  maxLength={2000}
                  value={comment}
                  disabled={submittingFeedback}
                  onChange={(event) => {
                    setComment(event.target.value)
                    setFeedbackErrors((prev) => ({ ...prev, comment: undefined }))
                  }}
                  placeholder="Share any comments about the resolution quality or timeliness..."
                  aria-invalid={feedbackErrors.comment ? true : undefined}
                />
                {feedbackErrors.comment ? <FieldError>{feedbackErrors.comment}</FieldError> : null}
              </Field>

              <div>
                <Button type="submit" variant="secondary" disabled={submittingFeedback}>
                  {submittingFeedback ? <Spinner aria-hidden="true" role="presentation" /> : null}
                  {submittingFeedback ? 'Submitting feedback…' : 'Submit Feedback'}
                </Button>
              </div>
            </form>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
