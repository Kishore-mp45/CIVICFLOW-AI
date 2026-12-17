import { FactorFields } from '@/features/priority/FactorFields'
import { priorityLabel, ratedOnly, unknownFactors } from '@/utils/priority'
import {
  AlertTriangleIcon,
  BookOpenIcon,
  CheckCircle2Icon,
  CircleAlertIcon,
  FileIcon,
  MapPinIcon,
  SparklesIcon,
} from 'lucide-react'
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { fileUrl } from '@/api/complaints'
import { getReviewDetail, submitReviewDecision } from '@/api/reviews'
import { PIPELINE_STAGES_META, getComplaintWorkflowTrace } from '@/api/workflow'
import { SelectField } from '@/components/common/SelectField'
import { StatusBadge } from '@/components/common/StatusBadge'
import { TextField } from '@/components/common/TextField'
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
import { ComplaintTimelineCard } from '@/features/timeline/ComplaintTimelineCard'
import { AgentPipelineStepper } from '@/features/workflow/AgentPipelineStepper'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { formatSize } from '@/utils/uploadLimits'
import { collectErrors, validateRequired } from '@/utils/validation'

const TONE_CLASSES = {
  neutral: 'bg-tone-neutral text-tone-neutral-foreground',
  info: 'bg-tone-info text-tone-info-foreground',
  progress: 'bg-tone-progress text-tone-progress-foreground',
  warning: 'bg-tone-warning text-tone-warning-foreground',
  success: 'bg-tone-success text-tone-success-foreground',
  danger: 'bg-tone-danger text-tone-danger-foreground',
}

const PRIORITY_OPTIONS = [
  { value: 'low', label: priorityLabel('low') },
  { value: 'medium', label: priorityLabel('medium') },
  { value: 'high', label: priorityLabel('high') },
  { value: 'critical', label: priorityLabel('critical') },
]

const PRIORITY_TONES = {
  low: 'neutral',
  medium: 'info',
  high: 'warning',
  critical: 'danger',
}

const REASON_LABELS = {
  urgent_hazard: 'Urgent: danger to life',
  possible_hazard: 'Possible hazard',
  low_confidence: 'Low AI confidence',
  poor_evidence: 'Evidence is unclear',
  other_or_multiple_issues: 'Other or multiple issues',
  contradiction: 'Contradiction in report',
  location_problem: 'Check the location',
  missing_factor: 'Priority information missing',
  no_or_multiple_departments: 'Confirm department',
  missing_details: 'Details missing',
  possible_duplicate: 'Possible duplicate',
  details_still_missing: 'Details still missing',
  out_of_jurisdiction: 'Outside jurisdiction',
  unclear_jurisdiction: 'Unclear jurisdiction',
  missing_department: 'No matching department',
  no_department_match: 'No matching department',
  pilot_approval: 'Pilot approval',
  agent_failure: 'AI processing failure',
  work_order_returned: 'Returned work order',
  primary_complaint_closed: 'Linked primary complaint closed',
  reopen_requested: 'Reopen requested',
  multiple_issues: 'Multiple issues',
}

const DECISION_LABELS = {
  approve: 'Approve',
  edit: 'Edit & Continue',
  request_information: 'Request Information',
  confirm_duplicate: 'Confirm Duplicate',
  reject: 'Reject',
  assign_manually: 'Assign Manually',
  decline_reopen: 'Decline Reopen',
}

const EXTRACTION_LABELS = {
  image_findings: 'Image findings',
  transcript: 'Audio transcript',
  document_text: 'Document text',
}

function formatCode(code) {
  if (!code) return ''
  return String(code)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

function formatConfidence(value) {
  if (typeof value !== 'number' || Number.isNaN(value)) return null
  return `${Math.round(value * 100)}%`
}

function formatPageRange(pageStart, pageEnd) {
  if (pageStart != null && pageEnd != null) {
    return pageStart === pageEnd ? `Page ${pageStart}` : `Pages ${pageStart}–${pageEnd}`
  }
  if (pageStart != null) return `Page ${pageStart}`
  if (pageEnd != null) return `Page ${pageEnd}`
  return null
}

function isHazardReview(review) {
  return Boolean(review?.is_hazard) || (review?.reasons ?? []).includes('possible_hazard')
}

function buildFallbackStages(agentRuns, agentOutputs, review) {
  const latestRunByAgent = new Map()
  for (const run of agentRuns) {
    if (!run?.agent) continue
    latestRunByAgent.set(run.agent, run)
  }

  return PIPELINE_STAGES_META.map((meta) => {
    const run = latestRunByAgent.get(meta.agent)
    const output = agentOutputs?.[meta.agent] ?? run?.output ?? null
    let status = 'pending'
    if (run) {
      status = run.outcome === 'ok' ? 'completed' : 'failed'
    } else if (output) {
      status = 'completed'
    } else if (review?.status === 'open' && review?.step === meta.agent) {
      status = 'waiting'
    }
    return {
      agent: meta.agent,
      step_number: meta.step_number,
      title: meta.title,
      description: meta.description,
      status,
      attempt: run?.attempt ?? null,
      model: run?.model ?? null,
      prompt_version: run?.prompt_version ?? null,
      duration_ms: run?.duration_ms ?? null,
      input_tokens: run?.input_tokens ?? null,
      output_tokens: run?.output_tokens ?? null,
      output,
      error: run?.error ?? null,
      created_at: run?.created_at ?? null,
    }
  })
}

function ReviewDecisionPanel({ detail, onSubmitted, onConflict }) {
  const {
    review,
    complaint,
    agent_outputs: agentOutputs = {},
    priority_assessment: priorityAssessment,
    duplicate_candidates: duplicateCandidates = [],
    available_categories: availableCategories = [],
    available_departments: availableDepartments = [],
  } = detail

  const formRef = useRef(null)
  const reasonId = useId()
  const questionId = useId()
  const editSummaryId = useId()
  const manualSummaryId = useId()

  const isReopenStep = review.reasons?.includes('reopen_requested')
  const canResume = detail.can_resume
  const decisionOptions = useMemo(() => {
    const base = [
      {
        value: 'approve',
        label: 'Approve',
        description: 'Accept the AI output and continue. A failed step is tried again.',
      },
      {
        value: 'edit',
        label: 'Edit & Continue',
        description: 'Adjust category, priority, department, or work order draft and continue.',
      },
      {
        value: 'request_information',
        label: 'Request Information',
        description: 'Pause and ask the citizen a clarifying question.',
      },
      {
        value: 'confirm_duplicate',
        label: 'Confirm Duplicate',
        description: 'Link this complaint to an existing primary complaint.',
      },
      {
        value: 'reject',
        label: 'Reject',
        description: 'Reject this complaint with a recorded reason.',
      },
      {
        value: 'assign_manually',
        label: 'Assign Manually',
        description: 'Create a work order directly for a department.',
      },
    ]
    if (isReopenStep) {
      base.push({
        value: 'decline_reopen',
        label: 'Decline Reopen',
        description: 'Decline the reopening request and return the complaint to Closed.',
      })
    }
    // Without a paused AI run there is nothing to approve or edit.
    return canResume ? base : base.filter((option) => !['approve', 'edit'].includes(option.value))
  }, [isReopenStep, canResume])

  const initialCategoryId = String(
    complaint.category?.id ??
      agentOutputs.complaint?.category_id ??
      complaint.suggested_category?.id ??
      '',
  )
  const initialPriority =
    priorityAssessment?.override_level ??
    priorityAssessment?.level ??
    complaint.priority_level ??
    ''
  const initialDepartmentId = String(agentOutputs.department?.department_id ?? '')
  const initialWoTitle = agentOutputs.resolution?.title ?? ''
  const initialWoSummary = agentOutputs.resolution?.summary ?? ''
  const initialQuestion = agentOutputs.verification?.citizen_question ?? ''
  const openCandidate = duplicateCandidates.find((cand) => cand.candidate_is_open)
  const initialPrimaryId = openCandidate ? String(openCandidate.candidate_id) : ''

  // Factors nobody could determine. Staff fill them in, or the department checks them on site.
  const missingFactors = review.reasons?.includes('missing_factor')
    ? unknownFactors(priorityAssessment)
    : []
  const [factorValues, setFactorValues] = useState({})
  const [decision, setDecision] = useState(() => {
    if (!canResume || review.reasons?.includes('agent_failure')) return 'assign_manually'
    return missingFactors.length > 0 ? 'edit' : 'approve'
  })
  const [reason, setReason] = useState('')
  const [editCategoryId, setEditCategoryId] = useState(initialCategoryId)
  const [editPriorityLevel, setEditPriorityLevel] = useState(initialPriority)
  const [editDepartmentId, setEditDepartmentId] = useState(initialDepartmentId)
  const [editWoTitle, setEditWoTitle] = useState(initialWoTitle)
  const [editWoSummary, setEditWoSummary] = useState(initialWoSummary)
  const [question, setQuestion] = useState(initialQuestion)
  const [primaryComplaintId, setPrimaryComplaintId] = useState(initialPrimaryId)
  const [manualDepartmentId, setManualDepartmentId] = useState(initialDepartmentId)
  const [manualWoTitle, setManualWoTitle] = useState(initialWoTitle)
  const [manualWoSummary, setManualWoSummary] = useState(initialWoSummary)

  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useFocusFirstError(formRef, errors)

  const categoryOptions = availableCategories.map((c) => ({ value: String(c.id), label: c.name }))
  const departmentOptions = availableDepartments.map((d) => ({
    value: String(d.id),
    label: d.name,
  }))
  const candidateOptions = duplicateCandidates.map((cand) => ({
    value: String(cand.candidate_id),
    label: `${cand.candidate_reference || `#${cand.candidate_id}`} — ${cand.candidate_is_open ? 'Open' : 'Closed'}${cand.distance_m != null ? ` (${Math.round(Number(cand.distance_m))} m)` : ''}`,
  }))

  function clearFieldError(key) {
    setErrors((prev) => {
      if (!prev[key]) return prev
      const next = { ...prev }
      delete next[key]
      return next
    })
  }

  function changedEdits() {
    const edits = {}
    if (editCategoryId && editCategoryId !== initialCategoryId) {
      edits.category_id = Number(editCategoryId)
    }
    if (editPriorityLevel && editPriorityLevel !== initialPriority) {
      edits.priority_level = editPriorityLevel
    }
    if (editDepartmentId && editDepartmentId !== initialDepartmentId) {
      edits.department_id = Number(editDepartmentId)
    }
    const draft = {}
    if (editWoTitle.trim() && editWoTitle.trim() !== initialWoTitle.trim()) {
      draft.title = editWoTitle.trim()
    }
    if (editWoSummary.trim() && editWoSummary.trim() !== initialWoSummary.trim()) {
      draft.summary = editWoSummary.trim()
    }
    if (Object.keys(draft).length > 0) edits.work_order_draft = draft
    if (missingFactors.length > 0) {
      const ratings = ratedOnly(factorValues)
      if (Object.keys(ratings).length > 0) edits.factor_ratings = ratings
      if (Object.keys(ratings).length < missingFactors.length) edits.site_inspection = true
    }
    return edits
  }

  function validateForm() {
    if (decision === 'reject' || decision === 'decline_reopen') {
      return collectErrors({
        reason: validateRequired(reason, 'Provide a reason before submitting this decision.'),
      })
    }
    if (decision === 'request_information') {
      return collectErrors({
        question: validateRequired(question, 'Enter the question to send to the citizen.'),
      })
    }
    if (decision === 'confirm_duplicate') {
      const trimmed = primaryComplaintId.trim()
      const parsed = Number(trimmed)
      let primaryError = null
      if (!trimmed) {
        primaryError = 'Select or enter the primary complaint ID.'
      } else if (!Number.isInteger(parsed) || parsed <= 0) {
        primaryError = 'Enter a valid numeric complaint ID.'
      } else if (parsed === complaint.id) {
        primaryError = 'A complaint cannot be marked as a duplicate of itself.'
      }
      return collectErrors({ primary_complaint_id: primaryError })
    }
    if (decision === 'assign_manually') {
      return collectErrors({
        department_id: manualDepartmentId ? null : 'Select a department for the work order.',
        work_order_title: validateRequired(manualWoTitle, 'Enter a work order title.'),
        work_order_summary: validateRequired(manualWoSummary, 'Enter a work order summary.'),
      })
    }
    if (decision === 'edit' && Object.keys(changedEdits()).length === 0) {
      return { edits: 'Change at least one field before continuing.' }
    }
    return {}
  }

  function buildPayload() {
    const cleanReason = reason.trim()
    const payload = { decision }
    if (cleanReason) payload.reason = cleanReason

    if (decision === 'edit') {
      payload.edits = changedEdits()
    } else if (decision === 'request_information') {
      payload.question = question.trim()
    } else if (decision === 'confirm_duplicate') {
      payload.primary_complaint_id = Number(primaryComplaintId.trim())
    } else if (decision === 'assign_manually') {
      payload.department_id = Number(manualDepartmentId)
      payload.work_order_title = manualWoTitle.trim()
      payload.work_order_summary = manualWoSummary.trim()
    }
    return payload
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError(null)

    const validationErrors = validateForm()
    setErrors(validationErrors)
    if (Object.keys(validationErrors).length > 0) {
      if (validationErrors.edits) setFormError(validationErrors.edits)
      return
    }

    setSubmitting(true)
    try {
      const updated = await submitReviewDecision(review.id, buildPayload())
      onSubmitted(updated)
    } catch (err) {
      if (err.status === 409 || err.code === 'already_decided') {
        onConflict(err.message)
        return
      }
      const fields = err.fields ?? {}
      const mapped = collectErrors({
        reason: fields.reason ?? fields.decision_reason,
        question: fields.question,
        primary_complaint_id: fields.primary_complaint_id,
        department_id: fields.department_id ?? fields['edits.department_id'],
        category_id: fields.category_id ?? fields['edits.category_id'],
        priority_level: fields.priority_level ?? fields['edits.priority_level'],
        work_order_title:
          fields.work_order_title ?? fields['edits.work_order_draft.title'] ?? fields.title,
        work_order_summary:
          fields.work_order_summary ?? fields['edits.work_order_draft.summary'] ?? fields.summary,
      })
      setErrors(mapped)
      if (Object.keys(mapped).length === 0 || fields.edits || fields.decision) {
        setFormError(fields.edits ?? fields.decision ?? err.message)
      }
    } finally {
      setSubmitting(false)
    }
  }

  const isDestructive = decision === 'reject' || decision === 'confirm_duplicate'

  return (
    <Card>
      <CardHeader>
        <CardTitle>Review decision</CardTitle>
        <CardDescription>
          Choose an action to resolve this review task. Every decision is audited.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form ref={formRef} onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
          {formError ? (
            <Alert variant="danger" role="alert">
              <CircleAlertIcon aria-hidden="true" />
              <AlertDescription>{formError}</AlertDescription>
            </Alert>
          ) : null}

          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-medium">Decision</legend>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {decisionOptions.map((option) => {
                const selected = decision === option.value
                return (
                  <label
                    key={option.value}
                    className={cn(
                      'flex cursor-pointer flex-col gap-1 rounded-lg border p-3 text-sm transition-colors',
                      selected
                        ? 'border-primary bg-secondary/50 ring-2 ring-primary/20'
                        : 'bg-card hover:bg-muted/40',
                    )}
                  >
                    <span className="flex items-center gap-2 font-medium">
                      <input
                        type="radio"
                        name="decision"
                        value={option.value}
                        checked={selected}
                        onChange={() => {
                          setDecision(option.value)
                          setErrors({})
                          setFormError(null)
                        }}
                        className="accent-primary"
                      />
                      {option.label}
                    </span>
                    <span className="text-xs text-muted-foreground">{option.description}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>

          {decision === 'edit' ? (
            <div className="flex flex-col gap-4 rounded-lg border bg-muted/20 p-4">
              {missingFactors.length > 0 ? (
                <fieldset className="flex flex-col gap-3">
                  <legend className="text-sm font-medium">Unknown factors</legend>
                  <p className="text-sm text-muted-foreground">
                    Fill in what you know. Anything left as &ldquo;Not known&rdquo; goes to the
                    department to check on site.
                  </p>
                  <FactorFields
                    names={missingFactors}
                    values={factorValues}
                    onChange={setFactorValues}
                  />
                </fieldset>
              ) : null}
              <div className="grid gap-4 sm:grid-cols-2">
                <SelectField
                  label="Category"
                  options={categoryOptions}
                  value={editCategoryId}
                  onValueChange={(val) => {
                    setEditCategoryId(val)
                    clearFieldError('category_id')
                  }}
                  placeholder={
                    categoryOptions.length > 0 ? 'Select category' : 'No active categories'
                  }
                  disabled={categoryOptions.length === 0}
                  error={errors.category_id}
                />
                <SelectField
                  label="Priority level"
                  options={PRIORITY_OPTIONS}
                  value={editPriorityLevel}
                  onValueChange={(val) => {
                    setEditPriorityLevel(val)
                    clearFieldError('priority_level')
                  }}
                  placeholder="Select priority"
                  error={errors.priority_level}
                />
              </div>

              <SelectField
                label="Department"
                options={departmentOptions}
                value={editDepartmentId}
                onValueChange={(val) => {
                  setEditDepartmentId(val)
                  clearFieldError('department_id')
                }}
                placeholder={
                  departmentOptions.length > 0 ? 'Select department' : 'No active departments'
                }
                disabled={departmentOptions.length === 0}
                error={errors.department_id}
              />

              <TextField
                label="Work order title"
                name="work_order_title"
                maxLength={200}
                value={editWoTitle}
                onChange={(event) => {
                  setEditWoTitle(event.target.value)
                  clearFieldError('work_order_title')
                }}
                error={errors.work_order_title}
              />

              <Field data-invalid={errors.work_order_summary ? true : undefined}>
                <FieldLabel htmlFor={editSummaryId}>Work order summary</FieldLabel>
                <Textarea
                  id={editSummaryId}
                  name="work_order_summary"
                  rows={4}
                  maxLength={4000}
                  value={editWoSummary}
                  onChange={(event) => {
                    setEditWoSummary(event.target.value)
                    clearFieldError('work_order_summary')
                  }}
                  aria-invalid={errors.work_order_summary ? true : undefined}
                />
                {errors.work_order_summary ? (
                  <FieldError>{errors.work_order_summary}</FieldError>
                ) : null}
              </Field>
            </div>
          ) : null}

          {decision === 'request_information' ? (
            <Field data-invalid={errors.question ? true : undefined}>
              <FieldLabel htmlFor={questionId}>Question for citizen</FieldLabel>
              <Textarea
                id={questionId}
                name="question"
                rows={3}
                value={question}
                onChange={(event) => {
                  setQuestion(event.target.value)
                  clearFieldError('question')
                }}
                placeholder="Ask the citizen for missing details or clearer evidence..."
                aria-invalid={errors.question ? true : undefined}
                required
              />
              <FieldDescription>
                Sent to the citizen while the complaint pauses in Needs information.
              </FieldDescription>
              {errors.question ? <FieldError>{errors.question}</FieldError> : null}
            </Field>
          ) : null}

          {decision === 'confirm_duplicate' ? (
            <div className="flex flex-col gap-4 rounded-lg border bg-muted/20 p-4">
              {candidateOptions.length > 0 ? (
                <SelectField
                  label="Select from detected candidates"
                  options={candidateOptions}
                  value={
                    candidateOptions.some((opt) => opt.value === primaryComplaintId)
                      ? primaryComplaintId
                      : ''
                  }
                  onValueChange={(val) => {
                    setPrimaryComplaintId(val)
                    clearFieldError('primary_complaint_id')
                  }}
                  placeholder="Choose a nearby complaint"
                />
              ) : null}
              <TextField
                label="Primary complaint ID"
                name="primary_complaint_id"
                inputMode="numeric"
                value={primaryComplaintId}
                onChange={(event) => {
                  setPrimaryComplaintId(event.target.value)
                  clearFieldError('primary_complaint_id')
                }}
                description="Numeric ID of the primary complaint this submission duplicates."
                error={errors.primary_complaint_id}
                required
              />
            </div>
          ) : null}

          {decision === 'assign_manually' ? (
            <div className="flex flex-col gap-4 rounded-lg border bg-muted/20 p-4">
              <SelectField
                label="Department"
                options={departmentOptions}
                value={manualDepartmentId}
                onValueChange={(val) => {
                  setManualDepartmentId(val)
                  clearFieldError('department_id')
                }}
                placeholder={
                  departmentOptions.length > 0 ? 'Select department' : 'No active departments'
                }
                disabled={departmentOptions.length === 0}
                error={errors.department_id}
              />
              <TextField
                label="Work order title"
                name="manual_work_order_title"
                maxLength={200}
                value={manualWoTitle}
                onChange={(event) => {
                  setManualWoTitle(event.target.value)
                  clearFieldError('work_order_title')
                }}
                error={errors.work_order_title}
                required
              />
              <Field data-invalid={errors.work_order_summary ? true : undefined}>
                <FieldLabel htmlFor={manualSummaryId}>Work order summary</FieldLabel>
                <Textarea
                  id={manualSummaryId}
                  name="manual_work_order_summary"
                  rows={4}
                  maxLength={4000}
                  value={manualWoSummary}
                  onChange={(event) => {
                    setManualWoSummary(event.target.value)
                    clearFieldError('work_order_summary')
                  }}
                  aria-invalid={errors.work_order_summary ? true : undefined}
                  required
                />
                {errors.work_order_summary ? (
                  <FieldError>{errors.work_order_summary}</FieldError>
                ) : null}
              </Field>
            </div>
          ) : null}

          <Field data-invalid={errors.reason ? true : undefined}>
            <FieldLabel htmlFor={reasonId}>
              {decision === 'reject' || decision === 'decline_reopen'
                ? 'Reason (required)'
                : 'Notes / reason (optional)'}
            </FieldLabel>
            <Textarea
              id={reasonId}
              name="reason"
              rows={3}
              value={reason}
              onChange={(event) => {
                setReason(event.target.value)
                clearFieldError('reason')
              }}
              placeholder={
                decision === 'reject'
                  ? 'Explain why this complaint is being rejected...'
                  : 'Record rationale for overrides or review notes...'
              }
              aria-invalid={errors.reason ? true : undefined}
              required={decision === 'reject' || decision === 'decline_reopen'}
            />
            {errors.reason ? <FieldError>{errors.reason}</FieldError> : null}
          </Field>

          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="submit"
              variant={isDestructive ? 'destructive' : 'default'}
              disabled={submitting}
            >
              {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
              {submitting ? 'Submitting…' : `Submit: ${DECISION_LABELS[decision] ?? decision}`}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

export default function ReviewDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })
  const [selectedChunkId, setSelectedChunkId] = useState(null)
  const [conflictNotice, setConflictNotice] = useState(null)
  const [successNotice, setSuccessNotice] = useState(null)
  const [traceState, setTraceState] = useState({ complaintId: null, data: null })

  const requestKey = `${id}:${refreshTick}`

  const reload = useCallback(() => {
    setRefreshTick((tick) => tick + 1)
  }, [])

  useEffect(() => {
    let active = true
    getReviewDetail(id)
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

  const detail = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const loading = result.key !== requestKey
  const complaintId = detail?.complaint?.id ?? null

  useEffect(() => {
    if (!complaintId) return undefined
    let active = true
    getComplaintWorkflowTrace(complaintId)
      .then((data) => {
        if (active) setTraceState({ complaintId, data })
      })
      .catch(() => {
        // Fallback stages built from review detail remain visible if trace is unavailable.
      })
    return () => {
      active = false
    }
  }, [complaintId, refreshTick])

  usePageTitle(
    detail?.complaint?.reference ? `Review ${detail.complaint.reference}` : 'Review complaint',
  )

  if (error && !detail) {
    return (
      <div className="flex flex-col gap-4">
        <Link to="/staff/reviews" className="text-sm text-primary underline underline-offset-4">
          Back to review queue
        </Link>
        <ErrorState error={error} title="This review task could not be loaded" onRetry={reload} />
      </div>
    )
  }

  if (loading && !detail) {
    return <LoadingState label="Loading review task" />
  }

  if (!detail) {
    return (
      <EmptyState
        title="Review task unavailable"
        description="Return to the review queue to choose another task."
        action={
          <Button variant="outline" onClick={() => navigate('/staff/reviews')}>
            Back to review queue
          </Button>
        }
      />
    )
  }

  const {
    review,
    complaint,
    files = [],
    extractions = [],
    agent_runs: agentRuns = [],
    agent_outputs: agentOutputs = {},
    citations = [],
    priority_assessment: priorityAssessment,
    duplicate_candidates: duplicateCandidates = [],
    nearby_context: nearbyContext = { open: [], closed: [] },
    information_requests: informationRequests = [],
    available_departments: availableDepartments = [],
  } = detail

  const hazard = isHazardReview(review)
  const fileById = new Map(files.map((file) => [file.id, file]))
  const deptById = new Map(availableDepartments.map((dept) => [dept.id, dept.name]))
  const citationById = new Map(citations.map((item) => [item.chunk_id, item]))

  const complaintAgent = agentOutputs.complaint ?? null
  const verificationAgent = agentOutputs.verification ?? null
  const prioritizationAgent = agentOutputs.prioritization ?? null
  const departmentAgent = agentOutputs.department ?? null
  const resolutionAgent = agentOutputs.resolution ?? null

  const factorEntries = priorityAssessment?.factors
    ? Object.entries(priorityAssessment.factors)
    : prioritizationAgent?.factor_ratings
      ? Object.entries(prioritizationAgent.factor_ratings)
      : []

  const citedChunkIds = Array.from(
    new Set([
      ...citations.map((c) => c.chunk_id),
      ...(departmentAgent?.cited_chunk_ids ?? []),
      ...(resolutionAgent?.cited_chunk_ids ?? []),
    ]),
  )

  const resolvedPriorityLevel =
    priorityAssessment?.override_level ?? priorityAssessment?.level ?? complaint.priority_level
  const resolvedScore = priorityAssessment?.score ?? complaint.priority_score
  const pipelineStages =
    traceState.complaintId === complaint.id && traceState.data?.stages?.length
      ? traceState.data.stages
      : buildFallbackStages(agentRuns, agentOutputs, review)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/staff/reviews" className="text-sm text-primary underline underline-offset-4">
            Back to review queue
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl">{complaint.reference}</h1>
            <StatusBadge status={complaint.status} />
            {hazard ? (
              <Badge className={cn(TONE_CLASSES.danger, 'font-semibold')}>
                <AlertTriangleIcon aria-hidden="true" data-icon="inline-start" />
                Possible hazard
              </Badge>
            ) : null}
            {resolvedPriorityLevel ? (
              <Badge className={TONE_CLASSES[PRIORITY_TONES[resolvedPriorityLevel] ?? 'neutral']}>
                {priorityLabel(resolvedPriorityLevel)}
                {resolvedScore != null ? ` (${Number(resolvedScore).toFixed(0)}/100)` : ''}
              </Badge>
            ) : null}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Review #{review.id} · Queued {formatDateTime(review.created_at)}
            {review.step ? ` · Step: ${formatCode(review.step)}` : ''}
          </p>
        </div>
      </div>

      {conflictNotice ? (
        <Alert variant="warning" role="alert">
          <CircleAlertIcon aria-hidden="true" />
          <AlertTitle>Review already decided</AlertTitle>
          <AlertDescription>{conflictNotice}</AlertDescription>
        </Alert>
      ) : null}

      {successNotice ? (
        <Alert variant="success" role="status">
          <CheckCircle2Icon aria-hidden="true" />
          <AlertDescription>{successNotice}</AlertDescription>
        </Alert>
      ) : null}

      {hazard ? (
        <Alert variant="danger" role="status">
          <AlertTriangleIcon aria-hidden="true" />
          <AlertTitle>Possible safety hazard flagged</AlertTitle>
          <AlertDescription>
            {complaintAgent?.hazard_indicators?.length
              ? `Indicators: ${complaintAgent.hazard_indicators.join('; ')}.`
              : 'Verify whether immediate field escalation or manual assignment is needed.'}
          </AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Why this complaint is in review</CardTitle>
          {review.detail ? <CardDescription>{review.detail}</CardDescription> : null}
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {(review.reasons ?? []).length > 0 ? (
            review.reasons.map((reasonCode) => (
              <Badge
                key={reasonCode}
                className={
                  reasonCode.endsWith('_hazard') ? TONE_CLASSES.danger : TONE_CLASSES.warning
                }
              >
                {REASON_LABELS[reasonCode] ?? formatCode(reasonCode)}
              </Badge>
            ))
          ) : (
            <span className="text-sm text-muted-foreground">Standard review step</span>
          )}
        </CardContent>
      </Card>

      {review.status !== 'open' ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle>Decision recorded</CardTitle>
              <Badge className={TONE_CLASSES.success}>
                {DECISION_LABELS[review.decision] ?? formatCode(review.decision ?? review.status)}
              </Badge>
            </div>
            {review.decided_at ? (
              <CardDescription>Decided {formatDateTime(review.decided_at)}</CardDescription>
            ) : null}
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm">
            {review.decision_reason ? (
              <p>
                <span className="font-medium">Reason:</span> {review.decision_reason}
              </p>
            ) : null}
            {review.edits && Object.keys(review.edits).length > 0 ? (
              <pre className="overflow-x-auto rounded-md border bg-muted/40 p-3 text-xs">
                {JSON.stringify(review.edits, null, 2)}
              </pre>
            ) : null}
          </CardContent>
        </Card>
      ) : (
        <ReviewDecisionPanel
          key={`${review.id}:${review.status}:${review.decided_at ?? 'open'}`}
          detail={detail}
          onSubmitted={(updatedTask) => {
            setConflictNotice(null)
            setSuccessNotice(
              `Decision "${DECISION_LABELS[updatedTask.decision] ?? updatedTask.decision}" saved.`,
            )
            reload()
          }}
          onConflict={(message) => {
            setSuccessNotice(null)
            setConflictNotice(
              message ||
                'Another reviewer has already decided this task. Showing the latest saved decision.',
            )
            reload()
          }}
        />
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Complaint details</CardTitle>
            <CardDescription>
              Submitted {formatDateTime(complaint.created_at)}
              {complaint.category?.name ? ` · Category: ${complaint.category.name}` : ''}
              {complaint.suggested_category?.name
                ? ` · Citizen suggested: ${complaint.suggested_category.name}`
                : ''}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="text-sm whitespace-pre-wrap">
              {complaint.description ||
                'Submitted with uploaded files only (no written description).'}
            </p>

            <Separator />

            <div className="flex flex-col gap-1.5 text-sm">
              <div className="flex items-start gap-2">
                <MapPinIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
                <div>
                  <p className="font-medium">{complaint.address_text || 'Address not provided'}</p>
                  <p className="text-xs text-muted-foreground">
                    Coordinates: {complaint.latitude.toFixed(5)}, {complaint.longitude.toFixed(5)} ·
                    Source: {formatCode(complaint.location_source)}
                    {complaint.location_accuracy_m != null
                      ? ` (±${Math.round(Number(complaint.location_accuracy_m))} m)`
                      : ''}
                  </p>
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                Jurisdiction:{' '}
                {complaint.area_name ||
                  verificationAgent?.area_name ||
                  (verificationAgent?.jurisdiction_status
                    ? formatCode(verificationAgent.jurisdiction_status)
                    : 'Not matched')}
                {verificationAgent?.jurisdiction_message
                  ? ` — ${verificationAgent.jurisdiction_message}`
                  : ''}
              </p>
            </div>

            <Separator />

            <div className="flex flex-col gap-2">
              <h3 className="text-sm font-semibold">Evidence files ({files.length})</h3>
              {files.length === 0 ? (
                <p className="text-sm text-muted-foreground">No evidence files attached.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {files.map((file) => (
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
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Multimodal extractions</CardTitle>
            <CardDescription>
              Machine-read findings from photos, audio recordings, and attached documents.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {extractions.length === 0 ? (
              <p className="text-sm text-muted-foreground">No file extractions recorded.</p>
            ) : (
              extractions.map((item) => {
                const file = fileById.get(item.file_id)
                return (
                  <div key={item.id} className="flex flex-col gap-2 rounded-lg border p-3 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium">
                        {EXTRACTION_LABELS[item.kind] ?? formatCode(item.kind)}
                        {file ? ` — ${file.original_name}` : ''}
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {item.language ? <Badge variant="outline">{item.language}</Badge> : null}
                        {(item.quality_flags ?? []).map((flag) => (
                          <Badge key={flag} className={TONE_CLASSES.warning}>
                            {formatCode(flag)}
                          </Badge>
                        ))}
                      </div>
                    </div>
                    {item.content ? (
                      <p className="whitespace-pre-wrap text-muted-foreground">{item.content}</p>
                    ) : null}
                    {item.data && Object.keys(item.data).length > 0 ? (
                      <pre className="overflow-x-auto rounded bg-muted/40 p-2 text-xs">
                        {JSON.stringify(item.data, null, 2)}
                      </pre>
                    ) : null}
                    <p className="text-xs text-muted-foreground">Processor: {item.processor}</p>
                  </div>
                )
              })
            )}

            {informationRequests.length > 0 ? (
              <>
                <Separator />
                <div className="flex flex-col gap-2">
                  <h3 className="text-sm font-semibold">Citizen information requests</h3>
                  {informationRequests.map((req) => (
                    <div key={req.id} className="rounded-md border p-3 text-sm">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">Question</span>
                        <Badge variant="outline">{formatCode(req.status)}</Badge>
                      </div>
                      <p className="mt-1 text-muted-foreground">{req.question}</p>
                      {req.reply ? (
                        <p className="mt-2 border-t pt-2">
                          <span className="font-medium">Citizen reply:</span> {req.reply}
                        </p>
                      ) : null}
                    </div>
                  ))}
                </div>
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <section aria-labelledby="ai-outputs-heading" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SparklesIcon aria-hidden="true" className="size-5 text-primary" />
            <h2 id="ai-outputs-heading" className="text-xl">
              AI analysis & policy grounding
            </h2>
          </div>
          <Link
            to={`/staff/pipeline?complaintId=${complaint.id}`}
            className="text-sm text-primary underline underline-offset-4"
          >
            Open interactive pipeline view
          </Link>
        </div>

        <AgentPipelineStepper
          stages={pipelineStages}
          title="5-Agent Sequential Pipeline Flow"
          description="Sequential execution trace across Complaint, Verification, Prioritization, Department, and Resolution agents."
        />

        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">Complaint classification</CardTitle>
                {complaintAgent?.confidence != null ? (
                  <Badge variant="outline">
                    Confidence: {formatConfidence(complaintAgent.confidence)}
                  </Badge>
                ) : null}
              </div>
            </CardHeader>
            <CardContent className="flex flex-col gap-2 text-sm">
              {complaintAgent ? (
                <>
                  <p>
                    <span className="font-medium">Category:</span> {complaintAgent.category_name}
                  </p>
                  <p>
                    <span className="font-medium">Summary:</span> {complaintAgent.summary}
                  </p>
                  {complaintAgent.details?.length ? (
                    <div>
                      <p className="font-medium">Extracted details:</p>
                      <ul className="list-disc pl-5 text-muted-foreground">
                        {complaintAgent.details.map((detailItem, index) => (
                          <li key={index}>{detailItem}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {complaintAgent.hazard_indicators?.length ? (
                    <p className="text-destructive">
                      <span className="font-medium">Hazard indicators:</span>{' '}
                      {complaintAgent.hazard_indicators.join(', ')}
                    </p>
                  ) : null}
                  {complaintAgent.location_clues?.length ? (
                    <p className="text-muted-foreground">
                      <span className="font-medium text-foreground">Location clues:</span>{' '}
                      {complaintAgent.location_clues.join(', ')}
                    </p>
                  ) : null}
                </>
              ) : (
                <p className="text-muted-foreground">No classification output recorded.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">Verification & duplicates</CardTitle>
                {verificationAgent?.confidence != null ? (
                  <Badge variant="outline">
                    Confidence: {formatConfidence(verificationAgent.confidence)}
                  </Badge>
                ) : null}
              </div>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-sm">
              {verificationAgent ? (
                <>
                  <div className="flex flex-wrap gap-2">
                    <Badge
                      className={
                        verificationAgent.is_complete ? TONE_CLASSES.success : TONE_CLASSES.warning
                      }
                    >
                      {verificationAgent.is_complete ? 'Complete' : 'Incomplete'}
                    </Badge>
                    {verificationAgent.jurisdiction_status ? (
                      <Badge variant="outline">
                        Jurisdiction: {formatCode(verificationAgent.jurisdiction_status)}
                      </Badge>
                    ) : null}
                  </div>
                  {verificationAgent.missing_details?.length ? (
                    <div>
                      <p className="font-medium">Missing details:</p>
                      <ul className="list-disc pl-5 text-muted-foreground">
                        {verificationAgent.missing_details.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {verificationAgent.contradictions?.length ? (
                    <div>
                      <p className="font-medium">Contradictions:</p>
                      <ul className="list-disc pl-5 text-muted-foreground">
                        {verificationAgent.contradictions.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {verificationAgent.citizen_question ? (
                    <p>
                      <span className="font-medium">Suggested citizen question:</span>{' '}
                      {verificationAgent.citizen_question}
                    </p>
                  ) : null}
                </>
              ) : (
                <p className="text-muted-foreground">No verification output recorded.</p>
              )}

              <Separator />

              <div>
                <p className="font-medium">Duplicate candidates ({duplicateCandidates.length})</p>
                {duplicateCandidates.length === 0 ? (
                  <p className="mt-1 text-muted-foreground">
                    No nearby duplicate candidates flagged.
                  </p>
                ) : (
                  <ul className="mt-2 flex flex-col gap-2">
                    {duplicateCandidates.map((cand) => (
                      <li key={cand.id} className="rounded-md border p-2.5 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold">
                            {cand.candidate_reference || `Complaint #${cand.candidate_id}`} (ID{' '}
                            {cand.candidate_id})
                          </span>
                          <div className="flex flex-wrap gap-1.5">
                            <Badge
                              className={
                                cand.candidate_is_open ? TONE_CLASSES.info : TONE_CLASSES.neutral
                              }
                            >
                              {cand.candidate_is_open ? 'Open' : 'Closed'}
                            </Badge>
                            {cand.candidate_status ? (
                              <StatusBadge status={cand.candidate_status} />
                            ) : null}
                            {cand.distance_m != null ? (
                              <Badge variant="outline">
                                {Math.round(Number(cand.distance_m))} m away
                              </Badge>
                            ) : null}
                          </div>
                        </div>
                        {cand.candidate_description ? (
                          <p className="mt-1 line-clamp-2 text-muted-foreground">
                            {cand.candidate_description}
                          </p>
                        ) : null}
                        {cand.comparison ? (
                          <p className="mt-1 text-foreground">{cand.comparison}</p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {(nearbyContext.open?.length ?? 0) > 0 || (nearbyContext.closed?.length ?? 0) > 0 ? (
                <p className="text-xs text-muted-foreground">
                  Nearby context: {nearbyContext.open?.length ?? 0} open,{' '}
                  {nearbyContext.closed?.length ?? 0} closed complaints in search radius.
                </p>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">Priority scoring</CardTitle>
                {resolvedPriorityLevel ? (
                  <Badge
                    className={TONE_CLASSES[PRIORITY_TONES[resolvedPriorityLevel] ?? 'neutral']}
                  >
                    {priorityLabel(resolvedPriorityLevel)}
                    {resolvedScore != null ? ` · ${Number(resolvedScore).toFixed(2)}` : ''}
                  </Badge>
                ) : null}
              </div>
              {priorityAssessment ? (
                <CardDescription>
                  Config version #{priorityAssessment.config_version_id}
                  {priorityAssessment.override_level
                    ? ` · Staff override: ${formatCode(priorityAssessment.override_level)}`
                    : ''}
                </CardDescription>
              ) : null}
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-sm">
              {priorityAssessment?.override_reason ? (
                <p>
                  <span className="font-medium">Override reason:</span>{' '}
                  {priorityAssessment.override_reason}
                </p>
              ) : null}
              {factorEntries.length === 0 ? (
                <p className="text-muted-foreground">No priority scoring factors recorded.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {factorEntries.map(([factorName, factor]) => (
                    <li key={factorName} className="rounded-md border p-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium">{formatCode(factorName)}</span>
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                          {factor?.rating ? (
                            <Badge variant="secondary">{formatCode(factor.rating)}</Badge>
                          ) : null}
                          {factor?.weight != null ? (
                            <span className="text-muted-foreground">Weight {factor.weight}</span>
                          ) : null}
                          {factor?.value != null ? (
                            <span className="text-muted-foreground">Value {factor.value}</span>
                          ) : null}
                          {factor?.missing ? (
                            <Badge className={TONE_CLASSES.warning}>Missing</Badge>
                          ) : null}
                        </div>
                      </div>
                      {factor?.reason ? (
                        <p className="mt-1 text-xs text-muted-foreground">{factor.reason}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">Department routing & draft work order</CardTitle>
                {departmentAgent?.confidence != null ? (
                  <Badge variant="outline">
                    Confidence: {formatConfidence(departmentAgent.confidence)}
                  </Badge>
                ) : null}
              </div>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-sm">
              {departmentAgent ? (
                <div className="flex flex-col gap-1">
                  <p>
                    <span className="font-medium">Suggested department:</span>{' '}
                    {departmentAgent.department_id != null
                      ? deptById.get(departmentAgent.department_id) ||
                        `Department #${departmentAgent.department_id}`
                      : 'None matched'}
                  </p>
                  <p className="text-muted-foreground">{departmentAgent.reason}</p>
                </div>
              ) : (
                <p className="text-muted-foreground">No department routing output recorded.</p>
              )}

              <Separator />

              {resolutionAgent ? (
                <div className="flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">Draft work order</span>
                    {resolutionAgent.confidence != null ? (
                      <Badge variant="outline">
                        Confidence: {formatConfidence(resolutionAgent.confidence)}
                      </Badge>
                    ) : null}
                  </div>
                  <p className="font-medium">{resolutionAgent.title}</p>
                  <p className="whitespace-pre-wrap text-muted-foreground">
                    {resolutionAgent.summary}
                  </p>
                  {resolutionAgent.recommended_actions?.length ? (
                    <div>
                      <p className="font-medium">Recommended actions:</p>
                      <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                        {resolutionAgent.recommended_actions.map((item, idx) => {
                          const text = typeof item === 'string' ? item : item.action
                          const isAi = typeof item === 'object' && item?.is_ai_suggested
                          return (
                            <li key={idx}>
                              {text}
                              {isAi ? (
                                <span className="ml-1.5 text-xs text-muted-foreground">
                                  (AI-suggested)
                                </span>
                              ) : null}
                            </li>
                          )
                        })}
                      </ul>
                    </div>
                  ) : null}
                </div>
              ) : (
                <p className="text-muted-foreground">No draft work order generated yet.</p>
              )}
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <BookOpenIcon aria-hidden="true" className="size-4 text-primary" />
              <CardTitle className="text-base">Policy citations ({citedChunkIds.length})</CardTitle>
            </div>
            <CardDescription>
              Click any citation to inspect the full municipal policy passage.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {citedChunkIds.length === 0 ? (
              <p className="text-sm text-muted-foreground">No policy citations referenced.</p>
            ) : (
              <div className="flex flex-col gap-2">
                {citedChunkIds.map((chunkId) => {
                  const meta = citationById.get(chunkId)
                  const pageRange = meta ? formatPageRange(meta.page_start, meta.page_end) : null
                  return (
                    <button
                      key={chunkId}
                      type="button"
                      onClick={() => setSelectedChunkId(chunkId)}
                      className="flex flex-col gap-1 rounded-lg border bg-card p-3 text-left transition-colors hover:bg-muted/40"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-primary underline underline-offset-4">
                          {meta?.document_title || `Policy chunk #${chunkId}`}
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {meta?.version_label ? (
                            <Badge variant="secondary">v{meta.version_label}</Badge>
                          ) : null}
                          {pageRange ? <Badge variant="outline">{pageRange}</Badge> : null}
                          {meta?.section ? <Badge variant="outline">{meta.section}</Badge> : null}
                        </div>
                      </div>
                      {meta?.heading_path ? (
                        <p className="text-xs text-muted-foreground">{meta.heading_path}</p>
                      ) : null}
                      {meta?.excerpt ? (
                        <p className="line-clamp-2 text-sm text-muted-foreground">{meta.excerpt}</p>
                      ) : null}
                    </button>
                  )
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {agentRuns.length > 0 ? (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Agent execution trace</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {agentRuns.map((run) => (
                <div
                  key={run.id}
                  className="flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs"
                >
                  <span className="font-medium">{formatCode(run.agent)}</span>
                  <Badge
                    className={run.outcome === 'ok' ? TONE_CLASSES.success : TONE_CLASSES.danger}
                  >
                    {run.outcome}
                  </Badge>
                  {run.duration_ms != null ? (
                    <span className="text-muted-foreground">{run.duration_ms} ms</span>
                  ) : null}
                  {run.error ? <span className="text-destructive">{run.error}</span> : null}
                </div>
              ))}
            </CardContent>
          </Card>
        ) : null}
      </section>

      <ComplaintTimelineCard complaintId={complaint.id} includeAgentSteps />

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
