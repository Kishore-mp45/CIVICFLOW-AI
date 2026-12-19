import {
  CircleAlertIcon,
  FileIcon,
  Link2Icon,
  MessageSquareWarningIcon,
  PaperclipIcon,
  XIcon,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'

import {
  fileUrl,
  getComplaint,
  getTimeline,
  replyToInformationRequest,
  withdrawComplaint,
} from '@/api/complaints'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { StatusBadge } from '@/components/common/StatusBadge'
import { ErrorState, LoadingState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'
import { StatusRoute } from '@/features/complaints/StatusRoute'
import { ComplaintTimeline } from '@/features/timeline/ComplaintTimeline'
import { ResolutionActionsCard } from '@/features/feedback/ResolutionActionsCard'
import { usePageTitle } from '@/hooks/usePageTitle'
import { usePolling } from '@/hooks/usePolling'
import { formatDateTime } from '@/utils/format'
import {
  ACCEPT,
  MAX_DESCRIPTION,
  UPLOAD_LIMITS,
  checkFiles,
  formatSize,
} from '@/utils/uploadLimits'

const POLL_MS = 5000
const OPEN_POLL_MS = 15000
const FINISHED = ['CLOSED', 'REJECTED', 'DUPLICATE', 'WITHDRAWN']
const WITHDRAWABLE = ['SUBMITTED', 'PROCESSING', 'NEEDS_INFO', 'UNDER_REVIEW']
const BUSY = ['SUBMITTED', 'PROCESSING']

function InformationRequestCard({ complaintId, request, onReplied }) {
  const fileInputRef = useRef(null)
  const [reply, setReply] = useState('')
  const [files, setFiles] = useState([])
  const [errors, setErrors] = useState({})
  const [submitError, setSubmitError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  function addFiles(event) {
    const next = [...files, ...Array.from(event.target.files ?? [])]
    event.target.value = ''
    const problem = checkFiles(next)
    if (problem) {
      setErrors((prev) => ({ ...prev, files: problem }))
      return
    }
    setErrors((prev) => ({ ...prev, files: undefined }))
    setFiles(next)
  }

  function removeFile(index) {
    setFiles((prev) => prev.filter((_, i) => i !== index))
    setErrors((prev) => ({ ...prev, files: undefined }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitError(null)
    const trimmed = reply.trim()
    const nextErrors = {}
    if (!trimmed) {
      nextErrors.reply = 'Please enter your reply before submitting.'
    }
    const fileProblem = files.length > 0 ? checkFiles(files) : null
    if (fileProblem) {
      nextErrors.files = fileProblem
    }
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await replyToInformationRequest(complaintId, { reply: trimmed, files })
      setReply('')
      setFiles([])
      setErrors({})
      await onReplied()
    } catch (err) {
      const fields = err.fields ?? {}
      const replyFieldError = fields.reply ?? fields.reply_text
      const filesFieldError = fields.files
      setErrors({
        reply: replyFieldError,
        files: filesFieldError,
      })
      const hasOtherFields = Object.keys(fields).some(
        (key) => key !== 'reply' && key !== 'reply_text' && key !== 'files',
      )
      if ((!replyFieldError && !filesFieldError) || hasOtherFields) {
        setSubmitError(err.message || 'Could not send your reply. Please try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card aria-labelledby="info-request-heading">
      <CardHeader>
        <CardTitle id="info-request-heading" className="flex items-center gap-2 text-lg">
          <MessageSquareWarningIcon aria-hidden="true" className="size-5 shrink-0" />
          More information needed
        </CardTitle>
        {request.created_at ? (
          <CardDescription>Requested on {formatDateTime(request.created_at)}</CardDescription>
        ) : null}
      </CardHeader>
      <CardContent className="gap-4">
        <Alert variant="warning" role="region" aria-label="Requested information">
          <AlertDescription>
            <p className="text-xs font-medium">Question</p>
            <p className="mt-1 whitespace-pre-wrap wrap-anywhere">{request.question}</p>
          </AlertDescription>
        </Alert>

        <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          {submitError ? (
            <Alert variant="danger" role="alert">
              <CircleAlertIcon aria-hidden="true" />
              <AlertDescription>{submitError}</AlertDescription>
            </Alert>
          ) : null}

          <Field data-invalid={errors.reply ? true : undefined}>
            <FieldLabel htmlFor="info-reply">Your reply</FieldLabel>
            <Textarea
              id="info-reply"
              name="reply"
              rows={4}
              maxLength={MAX_DESCRIPTION}
              value={reply}
              disabled={submitting}
              onChange={(event) => {
                setReply(event.target.value)
                setErrors((prev) => ({ ...prev, reply: undefined }))
              }}
              placeholder="Share the requested details here…"
              aria-invalid={errors.reply ? true : undefined}
              aria-describedby="info-reply-hint"
            />
            <FieldDescription id="info-reply-hint">
              Provide the requested details so processing can continue. {reply.length}/
              {MAX_DESCRIPTION}
            </FieldDescription>
            {errors.reply ? <FieldError>{errors.reply}</FieldError> : null}
          </Field>

          <Field data-invalid={errors.files ? true : undefined}>
            <FieldLabel htmlFor="info-reply-files">Supporting files (optional)</FieldLabel>
            <input
              id="info-reply-files"
              ref={fileInputRef}
              type="file"
              multiple
              accept={ACCEPT}
              onChange={addFiles}
              disabled={submitting}
              className="sr-only"
              aria-describedby="info-reply-files-hint"
            />
            <div>
              <Button
                type="button"
                variant="outline"
                disabled={submitting}
                onClick={() => fileInputRef.current?.click()}
              >
                <PaperclipIcon aria-hidden="true" data-icon="inline-start" />
                Add files
              </Button>
            </div>
            <FieldDescription id="info-reply-files-hint">
              Up to {UPLOAD_LIMITS.image.max} photos, {UPLOAD_LIMITS.audio.max} voice recording and{' '}
              {UPLOAD_LIMITS.document.max} documents (PDF or Word). Do not include other
              people&apos;s personal details.
            </FieldDescription>
            {files.length > 0 ? (
              <ul className="flex flex-col gap-2">
                {files.map((file, index) => (
                  <li
                    key={`${file.name}-${file.size}-${index}`}
                    className="flex items-center justify-between gap-2 rounded-md border bg-background px-3 py-1"
                  >
                    <span className="min-w-0 truncate">
                      {file.name}{' '}
                      <span className="text-sm text-muted-foreground">
                        ({formatSize(file.size)})
                      </span>
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      disabled={submitting}
                      aria-label={`Remove ${file.name}`}
                      onClick={() => removeFile(index)}
                    >
                      <XIcon aria-hidden="true" />
                    </Button>
                  </li>
                ))}
              </ul>
            ) : null}
            {errors.files ? <FieldError>{errors.files}</FieldError> : null}
          </Field>

          <div>
            <Button type="submit" disabled={submitting}>
              {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
              {submitting ? 'Submitting reply…' : 'Submit Reply'}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

function DuplicatePrimaryCard({ primary }) {
  return (
    <Card aria-labelledby="duplicate-primary-heading">
      <CardHeader>
        <CardTitle id="duplicate-primary-heading" className="flex items-center gap-2 text-lg">
          <Link2Icon aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
          Linked primary complaint
        </CardTitle>
        <CardDescription>
          This complaint was linked as a duplicate of an earlier report. You can follow the progress
          of the primary complaint below.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-xs font-medium text-muted-foreground">Reference</dt>
            <dd className="mt-1 font-medium">{primary.reference}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-muted-foreground">Current status</dt>
            <dd className="mt-1">
              <StatusBadge status={primary.status} />
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-muted-foreground">Last updated</dt>
            <dd className="mt-1 text-sm">{formatDateTime(primary.updated_at)}</dd>
          </div>
        </dl>
      </CardContent>
    </Card>
  )
}

export default function ComplaintDetailPage() {
  const { id } = useParams()
  const { state } = useLocation()
  const [complaint, setComplaint] = useState(null)
  const [timeline, setTimeline] = useState([])
  const [error, setError] = useState(null)
  const [confirming, setConfirming] = useState(false)
  const [withdrawing, setWithdrawing] = useState(false)
  const [actionError, setActionError] = useState(null)
  const [replySent, setReplySent] = useState(false)
  // A confirmation from a card that has since gone away (a reopen request removes its card).
  const [notice, setNotice] = useState(null)
  const noticeRef = useRef(null)
  usePageTitle(complaint ? `Complaint ${complaint.reference}` : 'Complaint')

  const load = useCallback(async () => {
    try {
      const [c, t] = await Promise.all([getComplaint(id), getTimeline(id)])
      setComplaint(c)
      setTimeline(t)
      setError(null)
    } catch (err) {
      setError(err)
    }
  }, [id])

  useEffect(() => {
    // Fetching the complaint when the page opens is the intended use of this effect.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load()
  }, [load])

  // Keep checking while the complaint is open, so the citizen sees progress without reloading.
  // It is quick while the system is working on it, and slower once it waits for people.
  const open = Boolean(complaint) && !FINISHED.includes(complaint.status)
  usePolling(load, BUSY.includes(complaint?.status) ? POLL_MS : OPEN_POLL_MS, open)

  async function withdraw() {
    setWithdrawing(true)
    setActionError(null)
    try {
      await withdrawComplaint(id)
      setConfirming(false)
      await load()
    } catch (err) {
      setConfirming(false)
      setActionError(err.message)
    } finally {
      setWithdrawing(false)
    }
  }

  // The button that sent the request has gone, so move focus to its confirmation.
  useEffect(() => {
    if (notice) noticeRef.current?.focus()
  }, [notice])

  async function handleReplied() {
    setReplySent(true)
    await load()
  }

  if (error && !complaint) {
    return <ErrorState error={error} title="This complaint could not be loaded" onRetry={load} />
  }
  if (!complaint) return <LoadingState label="Loading your complaint" />

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <div>
        <Link to="/citizen" className="text-sm text-primary underline underline-offset-4">
          Back to my complaints
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl">{complaint.reference}</h1>
          <StatusBadge status={complaint.status} />
        </div>
      </div>

      <StatusRoute status={complaint.status} />

      {state?.justSent ? (
        <Alert variant="success" role="status">
          <AlertDescription>
            Your complaint was sent. Keep the reference <strong>{complaint.reference}</strong> to
            follow it.
          </AlertDescription>
        </Alert>
      ) : null}
      {replySent ? (
        <Alert variant="success" role="status">
          <AlertDescription>
            Your reply was sent. Your complaint is now being processed.
          </AlertDescription>
        </Alert>
      ) : null}
      {notice ? (
        <Alert
          ref={noticeRef}
          tabIndex={-1}
          variant="success"
          role="status"
          className="outline-none"
        >
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      ) : null}
      {actionError ? (
        <Alert variant="danger" role="alert">
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}

      {complaint.status === 'NEEDS_INFO' && complaint.open_information_request ? (
        <InformationRequestCard
          complaintId={id}
          request={complaint.open_information_request}
          onReplied={handleReplied}
        />
      ) : null}

      {complaint.status === 'DUPLICATE' && complaint.primary_complaint ? (
        <DuplicatePrimaryCard primary={complaint.primary_complaint} />
      ) : null}

      {complaint.status === 'RESOLVED' || complaint.status === 'CLOSED' ? (
        <ResolutionActionsCard
          complaint={complaint}
          timeline={timeline}
          onUpdated={load}
          onNotice={setNotice}
        />
      ) : null}

      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <section
          aria-labelledby="details"
          className="flex min-w-0 flex-col gap-2 rounded-lg border bg-card p-5"
        >
          <h2 id="details" className="text-lg">
            What you reported
          </h2>
          <p className="whitespace-pre-wrap wrap-anywhere">
            {complaint.description || 'You sent files without a written description.'}
          </p>
          {complaint.category ? (
            <p className="text-sm text-muted-foreground">Type: {complaint.category.name}</p>
          ) : null}
          {complaint.address_text ? (
            <p className="text-sm wrap-anywhere text-muted-foreground">{complaint.address_text}</p>
          ) : null}
          <p className="text-sm text-muted-foreground">
            Location: {complaint.latitude.toFixed(5)}, {complaint.longitude.toFixed(5)}
          </p>
          {complaint.files.some((file) => file.purpose !== 'completion_evidence') ? (
            <ul className="mt-2 flex flex-col gap-1">
              {complaint.files
                .filter((file) => file.purpose !== 'completion_evidence')
                .map((file) => (
                  <li key={file.id} className="wrap-anywhere">
                    <a
                      className="inline-flex items-center gap-2 text-primary underline underline-offset-4"
                      href={fileUrl(file.id)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <FileIcon aria-hidden="true" className="size-4" />
                      {file.original_name}{' '}
                      <span className="text-sm text-muted-foreground no-underline">
                        ({formatSize(file.size_bytes)})
                      </span>
                    </a>
                  </li>
                ))}
            </ul>
          ) : null}
        </section>

        <section
          aria-labelledby="progress"
          className="flex flex-col gap-4 rounded-lg border bg-card p-5"
        >
          <h2 id="progress" className="text-lg">
            Progress
          </h2>
          <ComplaintTimeline events={timeline} files={complaint.files} />
        </section>
      </div>

      {WITHDRAWABLE.includes(complaint.status) ? (
        <div>
          <Button variant="outline" onClick={() => setConfirming(true)}>
            Withdraw this complaint
          </Button>
        </div>
      ) : null}
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Withdraw this complaint?"
        description="It will be closed and no work will be done. You can send a new complaint later."
        confirmLabel="Withdraw"
        destructive
        pending={withdrawing}
        onConfirm={withdraw}
      />
    </div>
  )
}
