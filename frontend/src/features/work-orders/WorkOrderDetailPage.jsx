import { priorityLabel, unknownFactors } from '@/utils/priority'
import {
  BookOpenIcon,
  CameraIcon,
  CheckCircle2Icon,
  CircleAlertIcon,
  FileIcon,
  ImageIcon,
  MapPinIcon,
  MessageSquarePlusIcon,
  PlayIcon,
  RotateCcwIcon,
  SparklesIcon,
  XIcon,
} from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'

import { fileUrl } from '@/api/complaints'
import {
  addWorkOrderNote,
  completeWorkOrder,
  getWorkOrder,
  returnWorkOrder,
  startWorkOrder,
} from '@/api/workOrders'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { SelectField } from '@/components/common/SelectField'
import { StatusBadge } from '@/components/common/StatusBadge'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { Separator } from '@/components/ui/separator'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'
import { CitationSourceDialog } from '@/features/policies/CitationSourceDialog'
import { SiteInspectionCard } from '@/features/work-orders/SiteInspectionCard'
import { StaffActionsCard } from '@/features/work-orders/StaffActionsCard'
import { ComplaintTimelineCard } from '@/features/timeline/ComplaintTimelineCard'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import { formatDateTime } from '@/utils/format'
import { UPLOAD_LIMITS, formatSize, kindOf } from '@/utils/uploadLimits'
import { collectErrors, validateRequired } from '@/utils/validation'

const TONE_CLASSES = {
  neutral: 'bg-tone-neutral text-tone-neutral-foreground',
  info: 'bg-tone-info text-tone-info-foreground',
  progress: 'bg-tone-progress text-tone-progress-foreground',
  warning: 'bg-tone-warning text-tone-warning-foreground',
  success: 'bg-tone-success text-tone-success-foreground',
  danger: 'bg-tone-danger text-tone-danger-foreground',
}

const WORK_ORDER_STATUS_META = {
  OPEN: { label: 'Open', tone: 'info' },
  IN_PROGRESS: { label: 'In progress', tone: 'progress' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
}

const PRIORITY_TONES = {
  low: 'neutral',
  medium: 'info',
  high: 'warning',
  critical: 'danger',
}

const NOTE_VISIBILITY_OPTIONS = [
  { value: 'internal', label: 'Internal (staff and officers only)' },
  { value: 'public', label: 'Public (visible to citizen)' },
]

function formatCode(code) {
  if (!code) return ''
  return String(code)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

function formatPageRange(pageStart, pageEnd) {
  if (pageStart != null && pageEnd != null) {
    return pageStart === pageEnd ? `Page ${pageStart}` : `Pages ${pageStart}–${pageEnd}`
  }
  if (pageStart != null) return `Page ${pageStart}`
  if (pageEnd != null) return `Page ${pageEnd}`
  return null
}

function normalizeWorkOrderDetail(data) {
  if (!data) return null
  const workOrder = data.work_order ?? data
  const complaint = data.complaint ?? workOrder.complaint ?? null
  const files = data.files ?? complaint?.files ?? workOrder.files ?? []
  const notes = data.notes ?? workOrder.notes ?? []
  const citations = data.citations ?? workOrder.citations ?? []
  return { workOrder, complaint, files, notes, citations }
}

function WorkOrderStatusBadge({ status }) {
  const meta = WORK_ORDER_STATUS_META[status] ?? {
    label: formatCode(status) || 'Unknown',
    tone: 'neutral',
  }
  return <Badge className={TONE_CLASSES[meta.tone]}>{meta.label}</Badge>
}

function FileGallery({ files, emptyText }) {
  if (files.length === 0) {
    return <p className="text-sm text-muted-foreground">{emptyText}</p>
  }

  const images = files.filter((file) => file.media_kind === 'image')
  const otherFiles = files.filter((file) => file.media_kind !== 'image')

  return (
    <div className="flex flex-col gap-3">
      {images.length > 0 ? (
        <ul className="grid gap-3 sm:grid-cols-2">
          {images.map((file) => (
            <li key={file.id} className="overflow-hidden rounded-lg border bg-background">
              <a
                href={fileUrl(file.id)}
                target="_blank"
                rel="noreferrer"
                className="block focus-visible:outline-none"
              >
                <img
                  src={fileUrl(file.id)}
                  alt={file.original_name}
                  className="h-40 w-full object-cover"
                />
                <div className="flex items-center justify-between gap-2 border-t px-3 py-2 text-xs">
                  <span className="min-w-0 truncate font-medium text-primary underline underline-offset-4">
                    {file.original_name}
                  </span>
                  <span className="shrink-0 text-muted-foreground">
                    {formatSize(file.size_bytes)}
                  </span>
                </div>
              </a>
            </li>
          ))}
        </ul>
      ) : null}

      {otherFiles.length > 0 ? (
        <ul className="flex flex-col gap-2">
          {otherFiles.map((file) => (
            <li key={file.id} className="rounded-md border p-2.5 text-sm">
              <a
                className="inline-flex items-center gap-2 font-medium text-primary underline underline-offset-4"
                href={fileUrl(file.id)}
                target="_blank"
                rel="noreferrer"
              >
                <FileIcon aria-hidden="true" className="size-4 shrink-0" />
                <span>{file.original_name}</span>
              </a>
              <span className="ml-2 text-xs text-muted-foreground">
                {formatCode(file.media_kind)} · {formatSize(file.size_bytes)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

function CompleteWorkOrderCard({ workOrderId, onCompleted }) {
  const formRef = useRef(null)
  const fileInputRef = useRef(null)
  const noteId = useId()
  const photoId = useId()
  const [resolutionNote, setResolutionNote] = useState('')
  const [photo, setPhoto] = useState(null)
  const [errors, setErrors] = useState({})
  const [submitError, setSubmitError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useFocusFirstError(formRef, errors)

  function handlePhotoChange(event) {
    const selected = event.target.files?.[0] ?? null
    event.target.value = ''
    if (!selected) return

    if (kindOf(selected) !== 'image') {
      setErrors((prev) => ({
        ...prev,
        photo: 'Choose a JPG, PNG, or WebP photo for completion evidence.',
      }))
      return
    }
    if (selected.size > UPLOAD_LIMITS.image.maxBytes) {
      setErrors((prev) => ({
        ...prev,
        photo: `${selected.name} is larger than ${UPLOAD_LIMITS.image.maxBytes / (1024 * 1024)} MB.`,
      }))
      return
    }
    setErrors((prev) => ({ ...prev, photo: undefined }))
    setPhoto(selected)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitError(null)
    const nextErrors = collectErrors({
      resolution_note: validateRequired(
        resolutionNote,
        'Enter a resolution note describing the completed work.',
      ),
    })
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await completeWorkOrder(workOrderId, {
        resolutionNote: resolutionNote.trim(),
        photo,
      })
      setResolutionNote('')
      setPhoto(null)
      setErrors({})
      await onCompleted()
    } catch (err) {
      const fields = err.fields ?? {}
      const noteErr = fields.resolution_note ?? fields.resolutionNote
      const photoErr = fields.photo ?? fields.files
      setErrors(collectErrors({ resolution_note: noteErr, photo: photoErr }))
      if (!noteErr && !photoErr) {
        setSubmitError(err.message || 'Could not complete work order. Please try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card aria-labelledby="complete-work-heading">
      <CardHeader>
        <CardTitle id="complete-work-heading" className="text-lg">
          Complete work order
        </CardTitle>
        <CardDescription>
          Record what was done to resolve the issue. A resolution note is required; completion photo
          evidence is optional.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form ref={formRef} onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
          {submitError ? (
            <Alert variant="danger" role="alert">
              <CircleAlertIcon aria-hidden="true" />
              <AlertDescription>{submitError}</AlertDescription>
            </Alert>
          ) : null}

          <Field data-invalid={errors.resolution_note ? true : undefined}>
            <FieldLabel htmlFor={noteId}>Resolution note (required)</FieldLabel>
            <Textarea
              id={noteId}
              name="resolution_note"
              rows={4}
              maxLength={4000}
              value={resolutionNote}
              disabled={submitting}
              onChange={(event) => {
                setResolutionNote(event.target.value)
                setErrors((prev) => ({ ...prev, resolution_note: undefined }))
              }}
              placeholder="Describe the repair or field action taken..."
              aria-invalid={errors.resolution_note ? true : undefined}
              required
            />
            {errors.resolution_note ? <FieldError>{errors.resolution_note}</FieldError> : null}
          </Field>

          <Field data-invalid={errors.photo ? true : undefined}>
            <FieldLabel htmlFor={photoId}>Completion evidence photo (optional)</FieldLabel>
            <input
              id={photoId}
              ref={fileInputRef}
              type="file"
              accept=".jpg,.jpeg,.png,.webp"
              onChange={handlePhotoChange}
              disabled={submitting}
              className="sr-only"
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={submitting}
                onClick={() => fileInputRef.current?.click()}
              >
                <CameraIcon aria-hidden="true" data-icon="inline-start" />
                {photo ? 'Replace photo' : 'Attach completion photo'}
              </Button>
              {photo ? (
                <div className="flex items-center gap-2 rounded-md border bg-background px-3 py-1.5 text-sm">
                  <span className="max-w-56 truncate">{photo.name}</span>
                  <span className="text-xs text-muted-foreground">({formatSize(photo.size)})</span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="size-6"
                    disabled={submitting}
                    aria-label={`Remove ${photo.name}`}
                    onClick={() => setPhoto(null)}
                  >
                    <XIcon aria-hidden="true" className="size-3.5" />
                  </Button>
                </div>
              ) : null}
            </div>
            <FieldDescription>Accepted formats: JPG, PNG, WebP up to 10 MB.</FieldDescription>
            {errors.photo ? <FieldError>{errors.photo}</FieldError> : null}
          </Field>

          <div>
            <Button type="submit" disabled={submitting}>
              {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
              {submitting ? 'Completing…' : 'Complete Work'}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

function AddNoteForm({ workOrderId, onNoteAdded }) {
  const formRef = useRef(null)
  const bodyId = useId()
  const [body, setBody] = useState('')
  const [visibility, setVisibility] = useState('internal')
  const [errors, setErrors] = useState({})
  const [submitError, setSubmitError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useFocusFirstError(formRef, errors)

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitError(null)
    const nextErrors = collectErrors({
      body: validateRequired(body, 'Enter a note before saving.'),
    })
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await addWorkOrderNote(workOrderId, {
        body: body.trim(),
        visibility,
      })
      setBody('')
      setErrors({})
      await onNoteAdded()
    } catch (err) {
      const fields = err.fields ?? {}
      setErrors(collectErrors({ body: fields.body, visibility: fields.visibility }))
      if (!fields.body && !fields.visibility) {
        setSubmitError(err.message || 'Could not add note. Please try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form ref={formRef} onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
      {submitError ? (
        <Alert variant="danger" role="alert">
          <CircleAlertIcon aria-hidden="true" />
          <AlertDescription>{submitError}</AlertDescription>
        </Alert>
      ) : null}

      <Field data-invalid={errors.body ? true : undefined}>
        <FieldLabel htmlFor={bodyId}>Add note</FieldLabel>
        <Textarea
          id={bodyId}
          name="note_body"
          rows={3}
          maxLength={4000}
          value={body}
          disabled={submitting}
          onChange={(event) => {
            setBody(event.target.value)
            setErrors((prev) => ({ ...prev, body: undefined }))
          }}
          placeholder="Record inspection findings, field updates, or citizen communication..."
          aria-invalid={errors.body ? true : undefined}
          required
        />
        {errors.body ? <FieldError>{errors.body}</FieldError> : null}
      </Field>

      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
        <SelectField
          label="Visibility"
          options={NOTE_VISIBILITY_OPTIONS}
          value={visibility}
          onValueChange={(val) => {
            setVisibility(val)
            setErrors((prev) => ({ ...prev, visibility: undefined }))
          }}
          disabled={submitting}
          error={errors.visibility}
        />
        <Button type="submit" variant="outline" disabled={submitting}>
          {submitting ? (
            <Spinner aria-hidden="true" role="presentation" />
          ) : (
            <MessageSquarePlusIcon aria-hidden="true" data-icon="inline-start" />
          )}
          {submitting ? 'Saving…' : 'Add Note'}
        </Button>
      </div>
    </form>
  )
}

export default function WorkOrderDetailPage() {
  const { id } = useParams()
  // Staff and Admins open the same page under /staff. Only officers carry out the work.
  const staffView = useLocation().pathname.startsWith('/staff')
  const listPath = staffView ? '/staff/work-orders' : '/officer/work-orders'
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })
  const [selectedChunkId, setSelectedChunkId] = useState(null)

  const [starting, setStarting] = useState(false)
  const [returnOpen, setReturnOpen] = useState(false)
  const [returnReason, setReturnReason] = useState('')
  const [returnError, setReturnError] = useState(null)
  const [returning, setReturning] = useState(false)

  const [actionError, setActionError] = useState(null)
  const [actionSuccess, setActionSuccess] = useState(null)

  const returnReasonId = useId()
  const requestKey = `${id}:${refreshTick}`

  const reload = useCallback(() => {
    setRefreshTick((tick) => tick + 1)
  }, [])

  useEffect(() => {
    let active = true
    getWorkOrder(id)
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [id, requestKey])

  const rawData = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const loading = result.key !== requestKey
  const normalized = normalizeWorkOrderDetail(rawData)
  const workOrder = normalized?.workOrder ?? null

  usePageTitle(workOrder?.reference ? `Work order ${workOrder.reference}` : 'Work order')

  async function handleStartWork() {
    setActionError(null)
    setActionSuccess(null)
    setStarting(true)
    try {
      await startWorkOrder(id)
      setActionSuccess('Work order started and marked In progress.')
      reload()
    } catch (err) {
      setActionError(err.message || 'Could not start work order.')
    } finally {
      setStarting(false)
    }
  }

  async function handleConfirmReturn() {
    const trimmed = returnReason.trim()
    if (!trimmed) {
      setReturnError('Provide a reason for returning this work order to staff.')
      return
    }
    setReturnError(null)
    setActionError(null)
    setActionSuccess(null)
    setReturning(true)
    try {
      await returnWorkOrder(id, { reason: trimmed })
      setReturnOpen(false)
      setReturnReason('')
      setActionSuccess('Work order returned to municipal staff for review.')
      reload()
    } catch (err) {
      const fields = err.fields ?? {}
      if (fields.reason) {
        setReturnError(fields.reason)
      } else {
        setReturnError(err.message || 'Could not return work order.')
      }
    } finally {
      setReturning(false)
    }
  }

  if (error && !normalized) {
    return (
      <div className="flex flex-col gap-4">
        <Link to={listPath} className="text-sm text-primary underline underline-offset-4">
          Back to work orders
        </Link>
        <ErrorState error={error} title="This work order could not be loaded" onRetry={reload} />
      </div>
    )
  }

  if (loading && !normalized) {
    return <LoadingState label="Loading work order" />
  }

  if (!normalized || !workOrder) {
    return (
      <EmptyState
        title="Work order unavailable"
        description="Return to your department queue to select another work order."
        action={
          <Button asChild variant="outline">
            <Link to={listPath}>Back to work orders</Link>
          </Button>
        }
      />
    )
  }

  const { complaint, files, notes, citations } = normalized
  const complaintFiles = files.filter((file) => !file.purpose || file.purpose === 'complaint')
  const completionFiles = files.filter((file) => file.purpose === 'completion_evidence')
  const recommendedActions = workOrder.recommended_actions ?? []
  const canReturn =
    !staffView && (workOrder.status === 'OPEN' || workOrder.status === 'IN_PROGRESS')
  const toInspect =
    !staffView && (workOrder.status === 'OPEN' || workOrder.status === 'IN_PROGRESS')
      ? unknownFactors(rawData?.priority_assessment)
      : []
  const departmentName =
    workOrder.department_name ??
    workOrder.department?.name ??
    (workOrder.department_id ? `Department #${workOrder.department_id}` : null)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to={listPath} className="text-sm text-primary underline underline-offset-4">
            Back to work orders
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl">{workOrder.reference || `WO #${workOrder.id}`}</h1>
            <WorkOrderStatusBadge status={workOrder.status} />
            {workOrder.priority_level ? (
              <Badge
                className={TONE_CLASSES[PRIORITY_TONES[workOrder.priority_level] ?? 'neutral']}
              >
                {priorityLabel(workOrder.priority_level)}
              </Badge>
            ) : null}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {departmentName ? `${departmentName} · ` : ''}
            Assigned {formatDateTime(workOrder.created_at)}
            {workOrder.started_at ? ` · Started ${formatDateTime(workOrder.started_at)}` : ''}
            {workOrder.completed_at ? ` · Completed ${formatDateTime(workOrder.completed_at)}` : ''}
            {workOrder.target_date ? ` · Target date: ${workOrder.target_date}` : ''}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!staffView && workOrder.status === 'OPEN' ? (
            <Button type="button" disabled={starting} onClick={handleStartWork}>
              {starting ? (
                <Spinner aria-hidden="true" role="presentation" />
              ) : (
                <PlayIcon aria-hidden="true" data-icon="inline-start" />
              )}
              {starting ? 'Starting…' : 'Start Work'}
            </Button>
          ) : null}
          {canReturn ? (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setReturnError(null)
                setReturnOpen(true)
              }}
            >
              <RotateCcwIcon aria-hidden="true" data-icon="inline-start" />
              Return to Staff
            </Button>
          ) : null}
        </div>
      </div>

      {actionSuccess ? (
        <Alert variant="success" role="status">
          <CheckCircle2Icon aria-hidden="true" />
          <AlertDescription>{actionSuccess}</AlertDescription>
        </Alert>
      ) : null}

      {actionError ? (
        <Alert variant="danger" role="alert">
          <CircleAlertIcon aria-hidden="true" />
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{workOrder.title}</CardTitle>
          <CardDescription>Work order scope and summary</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <p className="text-sm whitespace-pre-wrap wrap-anywhere">{workOrder.summary}</p>
          {workOrder.resolution_note ? (
            <Alert variant="success" role="region" aria-label="Resolution summary">
              <CheckCircle2Icon aria-hidden="true" />
              <AlertTitle>Resolution note</AlertTitle>
              <AlertDescription className="whitespace-pre-wrap wrap-anywhere">
                {workOrder.resolution_note}
              </AlertDescription>
            </Alert>
          ) : null}
          {workOrder.return_reason ? (
            <Alert variant="warning" role="region" aria-label="Return reason">
              <RotateCcwIcon aria-hidden="true" />
              <AlertTitle>Returned to staff</AlertTitle>
              <AlertDescription className="whitespace-pre-wrap wrap-anywhere">
                {workOrder.return_reason}
              </AlertDescription>
            </Alert>
          ) : null}
        </CardContent>
      </Card>

      {toInspect.length > 0 ? (
        <SiteInspectionCard
          key={toInspect.join()}
          workOrderId={workOrder.id}
          names={toInspect}
          onRecorded={() => {
            setActionSuccess('Findings saved. The priority was recalculated.')
            reload()
          }}
        />
      ) : null}

      {staffView ? (
        <StaffActionsCard
          // Remounts after a change, so the fields show the saved values.
          key={`${workOrder.updated_at}:${complaint?.updated_at}`}
          workOrder={workOrder}
          complaint={complaint}
          onChanged={(message) => {
            setActionError(null)
            setActionSuccess(message)
            reload()
          }}
        />
      ) : null}

      {!staffView && workOrder.status === 'IN_PROGRESS' ? (
        <CompleteWorkOrderCard
          workOrderId={workOrder.id}
          onCompleted={async () => {
            setActionError(null)
            setActionSuccess('Work order marked completed and citizen notified of resolution.')
            reload()
          }}
        />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-lg">Complaint location & description</CardTitle>
              <div className="flex flex-wrap items-center gap-2">
                {complaint?.reference || workOrder.complaint_reference ? (
                  <Badge variant="outline">
                    {complaint?.reference ?? workOrder.complaint_reference}
                  </Badge>
                ) : null}
                {complaint?.status ? <StatusBadge status={complaint.status} /> : null}
              </div>
            </div>
            {complaint?.category?.name || workOrder.category_name ? (
              <CardDescription>
                Category: {complaint?.category?.name ?? workOrder.category_name}
              </CardDescription>
            ) : null}
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="text-sm whitespace-pre-wrap wrap-anywhere">
              {complaint?.description ||
                workOrder.complaint_description ||
                'Submitted with uploaded files only (no written description).'}
            </p>

            <Separator />

            <div className="flex items-start gap-2 text-sm">
              <MapPinIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
              <div className="flex flex-col gap-0.5">
                <p className="font-medium wrap-anywhere">
                  {complaint?.address_text || workOrder.address_text || 'Address not provided'}
                </p>
                {complaint?.latitude != null && complaint?.longitude != null ? (
                  <p className="text-xs text-muted-foreground">
                    Coordinates: {Number(complaint.latitude).toFixed(5)},{' '}
                    {Number(complaint.longitude).toFixed(5)}
                    {complaint.location_source
                      ? ` · Source: ${formatCode(complaint.location_source)}`
                      : ''}
                    {complaint.location_accuracy_m != null
                      ? ` (±${Math.round(Number(complaint.location_accuracy_m))} m)`
                      : ''}
                  </p>
                ) : null}
                {complaint?.area_name ? (
                  <p className="text-xs text-muted-foreground">Area: {complaint.area_name}</p>
                ) : null}
              </div>
            </div>

            <Separator />

            <div className="flex flex-col gap-2">
              <h3 className="text-sm font-semibold">
                Original complaint evidence ({complaintFiles.length})
              </h3>
              <FileGallery
                files={complaintFiles}
                emptyText="No original complaint photos or files attached."
              />
            </div>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <SparklesIcon aria-hidden="true" className="size-4 text-primary" />
                  <CardTitle className="text-lg">Recommended actions</CardTitle>
                </div>
                <Badge className={TONE_CLASSES.info}>AI-suggested</Badge>
              </div>
              <CardDescription>
                AI-suggested guidance generated from municipal policy context. Verify field
                conditions before acting.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {recommendedActions.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No AI-suggested recommended actions for this work order.
                </p>
              ) : (
                <ol className="flex flex-col gap-2 pl-5 text-sm list-decimal">
                  {recommendedActions.map((item, idx) => {
                    const text = typeof item === 'string' ? item : item?.action
                    return (
                      <li key={idx}>
                        <span>{text}</span>
                        <span className="ml-1.5 text-xs text-muted-foreground">(AI-suggested)</span>
                      </li>
                    )
                  })}
                </ol>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <ImageIcon aria-hidden="true" className="size-4 text-primary" />
                <CardTitle className="text-lg">
                  Completion evidence ({completionFiles.length})
                </CardTitle>
              </div>
              <CardDescription>Photos uploaded upon completion of this work order.</CardDescription>
            </CardHeader>
            <CardContent>
              <FileGallery
                files={completionFiles}
                emptyText="No completion evidence photos uploaded yet."
              />
            </CardContent>
          </Card>
        </div>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <BookOpenIcon aria-hidden="true" className="size-4 text-primary" />
            <CardTitle className="text-lg">Policy citations ({citations.length})</CardTitle>
          </div>
          <CardDescription>
            Click any citation to inspect the full municipal policy passage.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {citations.length === 0 ? (
            <p className="text-sm text-muted-foreground">No policy citations linked.</p>
          ) : (
            <div className="flex flex-col gap-2">
              {citations.map((citation) => {
                const chunkId = citation.chunk_id ?? citation.policy_chunk_id ?? citation.id
                const pageRange = formatPageRange(citation.page_start, citation.page_end)
                return (
                  <button
                    key={chunkId}
                    type="button"
                    onClick={() => setSelectedChunkId(chunkId)}
                    className="flex flex-col gap-1 rounded-lg border bg-card p-3 text-left transition-colors hover:bg-muted/40"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-primary underline underline-offset-4">
                        {citation.document_title || `Policy chunk #${chunkId}`}
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {citation.version_label ? (
                          <Badge variant="secondary">v{citation.version_label}</Badge>
                        ) : null}
                        {pageRange ? <Badge variant="outline">{pageRange}</Badge> : null}
                        {citation.section ? (
                          <Badge variant="outline">{citation.section}</Badge>
                        ) : null}
                      </div>
                    </div>
                    {citation.heading_path ? (
                      <p className="text-xs text-muted-foreground">{citation.heading_path}</p>
                    ) : null}
                    {citation.excerpt ? (
                      <p className="line-clamp-2 text-sm text-muted-foreground">
                        {citation.excerpt}
                      </p>
                    ) : null}
                  </button>
                )
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Card aria-labelledby="work-order-notes-heading">
        <CardHeader>
          <CardTitle id="work-order-notes-heading" className="text-lg">
            Work order notes ({notes.length})
          </CardTitle>
          <CardDescription>
            Internal notes are visible to staff and department officers; public notes also appear on
            the citizen&apos;s timeline.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          {notes.length === 0 ? (
            <p className="text-sm text-muted-foreground">No notes recorded yet.</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {notes.map((note) => (
                <li key={note.id} className="rounded-lg border bg-background p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge
                        className={
                          note.visibility === 'public' ? TONE_CLASSES.info : TONE_CLASSES.neutral
                        }
                      >
                        {note.visibility === 'public' ? 'Public' : 'Internal'}
                      </Badge>
                      {note.author_email || note.author_name ? (
                        <span className="text-xs font-medium text-muted-foreground">
                          {note.author_name ?? note.author_email}
                        </span>
                      ) : null}
                    </div>
                    {note.created_at ? (
                      <span className="text-xs text-muted-foreground">
                        {formatDateTime(note.created_at)}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-2 whitespace-pre-wrap wrap-anywhere">{note.body}</p>
                </li>
              ))}
            </ul>
          )}

          <Separator />

          <AddNoteForm
            workOrderId={workOrder.id}
            onNoteAdded={async () => {
              setActionError(null)
              setActionSuccess('Note added to work order.')
              reload()
            }}
          />
        </CardContent>
      </Card>

      <ConfirmDialog
        open={returnOpen}
        onOpenChange={(open) => {
          setReturnOpen(open)
          if (!open) setReturnError(null)
        }}
        title="Return work order to staff?"
        description="This cancels the current work order and returns the complaint to municipal staff for re-triage."
        confirmLabel="Return to Staff"
        destructive
        pending={returning}
        onConfirm={handleConfirmReturn}
      >
        <Field data-invalid={returnError ? true : undefined}>
          <FieldLabel htmlFor={returnReasonId}>Reason for return (required)</FieldLabel>
          <Textarea
            id={returnReasonId}
            name="return_reason"
            rows={3}
            maxLength={2000}
            value={returnReason}
            disabled={returning}
            onChange={(event) => {
              setReturnReason(event.target.value)
              setReturnError(null)
            }}
            placeholder="Explain why this work order belongs to another department or needs staff review..."
            aria-invalid={returnError ? true : undefined}
            required
          />
          {returnError ? <FieldError>{returnError}</FieldError> : null}
        </Field>
      </ConfirmDialog>

      <ComplaintTimelineCard complaintId={complaint?.id} includeAgentSteps />

      <CitationSourceDialog
        open={selectedChunkId !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedChunkId(null)
        }}
        chunkId={selectedChunkId}
      />
    </div>
  )
}
