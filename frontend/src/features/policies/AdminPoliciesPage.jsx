import {
  CheckCircle2Icon,
  CircleAlertIcon,
  FileTextIcon,
  RefreshCwIcon,
  RotateCcwIcon,
  UploadIcon,
  XIcon,
} from 'lucide-react'
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import {
  activatePolicyVersion,
  deactivatePolicyVersion,
  listPolicies,
  reindexPolicyVersion,
  uploadPolicy,
} from '@/api/policies'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { TextField } from '@/components/common/TextField'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { Spinner } from '@/components/ui/spinner'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { formatSize } from '@/utils/uploadLimits'
import { collectErrors, validateRequired } from '@/utils/validation'

const POLL_MS = 5000
const MAX_POLICY_BYTES = 100 * 1024 * 1024
const POLICY_ACCEPT =
  '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document'

const TONE_CLASSES = {
  neutral: 'bg-tone-neutral text-tone-neutral-foreground',
  info: 'bg-tone-info text-tone-info-foreground',
  success: 'bg-tone-success text-tone-success-foreground',
  danger: 'bg-tone-danger text-tone-danger-foreground',
}

const POLICY_STATUS_META = {
  uploaded: { label: 'Uploaded', tone: 'neutral' },
  indexing: { label: 'Indexing', tone: 'info' },
  indexed: { label: 'Indexed', tone: 'success' },
  failed: { label: 'Failed', tone: 'danger' },
}

function PolicyStatusBadge({ status }) {
  const meta = POLICY_STATUS_META[status] ?? { label: String(status ?? 'Unknown'), tone: 'neutral' }
  return (
    <Badge className={cn(TONE_CLASSES[meta.tone])}>
      {status === 'indexing' ? (
        <Spinner aria-hidden="true" role="presentation" className="size-3" />
      ) : null}
      {meta.label}
    </Badge>
  )
}

function validatePolicyFile(file) {
  if (!file) return 'Select a PDF or Word (.docx) document.'
  const ext = file.name.split('.').pop()?.toLowerCase()
  if (ext !== 'pdf' && ext !== 'docx') {
    return `${file.name} is not supported. Upload a PDF or Word (.docx) document.`
  }
  if (file.size === 0) return `${file.name} is empty.`
  if (file.size > MAX_POLICY_BYTES) return `${file.name} is larger than 100 MB.`
  return null
}

function validateTitle(value) {
  const required = validateRequired(value, 'Enter a document title.')
  if (required) return required
  if (value.trim().length > 300) return 'Document title must be 300 characters or fewer.'
  return null
}

function validateVersionLabel(value) {
  const required = validateRequired(value, 'Enter a version label.')
  if (required) return required
  if (value.trim().length > 50) return 'Version label must be 50 characters or fewer.'
  return null
}

export default function AdminPoliciesPage() {
  usePageTitle('Policy documents')

  const formRef = useRef(null)
  const fileInputRef = useRef(null)
  const fileInputId = useId()

  const [documents, setDocuments] = useState(null)
  const [loadError, setLoadError] = useState(null)

  const [title, setTitle] = useState('')
  const [versionLabel, setVersionLabel] = useState('')
  const [file, setFile] = useState(null)
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [uploadSuccess, setUploadSuccess] = useState(null)
  const [uploading, setUploading] = useState(false)

  const [pendingVersionId, setPendingVersionId] = useState(null)
  const [actionError, setActionError] = useState(null)
  const [actionMessage, setActionMessage] = useState(null)
  const [withdrawing, setWithdrawing] = useState(null) // { docTitle, version }

  useFocusFirstError(formRef, errors)

  const loadDocuments = useCallback(async () => {
    try {
      const result = await listPolicies()
      setDocuments(Array.isArray(result) ? result : (result?.items ?? []))
      setLoadError(null)
    } catch (err) {
      setLoadError(err)
    }
  }, [])

  useEffect(() => {
    // Initial load when the page opens.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadDocuments()
  }, [loadDocuments])

  const hasInProgressVersion = useMemo(
    () =>
      (documents ?? []).some((doc) =>
        (doc.versions ?? []).some((v) => v.status === 'uploaded' || v.status === 'indexing'),
      ),
    [documents],
  )

  // Poll every 5 seconds while any policy version is queued or actively indexing.
  useEffect(() => {
    if (!hasInProgressVersion) return undefined
    const timer = setInterval(loadDocuments, POLL_MS)
    return () => clearInterval(timer)
  }, [hasInProgressVersion, loadDocuments])

  function handleFileChange(event) {
    const selected = event.target.files?.[0] ?? null
    event.target.value = ''
    if (!selected) return
    const fileError = validatePolicyFile(selected)
    if (fileError) {
      setErrors((prev) => ({ ...prev, file: fileError }))
      return
    }
    setFile(selected)
    setErrors((prev) => ({ ...prev, file: undefined }))
  }

  async function handleUpload(event) {
    event.preventDefault()
    setFormError(null)
    setUploadSuccess(null)

    const found = collectErrors({
      title: validateTitle(title),
      version_label: validateVersionLabel(versionLabel),
      file: validatePolicyFile(file),
    })
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setUploading(true)
    try {
      const cleanTitle = title.trim()
      const cleanVersion = versionLabel.trim()
      await uploadPolicy({ title: cleanTitle, versionLabel: cleanVersion, file })
      setTitle('')
      setVersionLabel('')
      setFile(null)
      setErrors({})
      setUploadSuccess(`Uploaded "${cleanTitle}" (${cleanVersion}). Indexing has been queued.`)
      await loadDocuments()
    } catch (err) {
      const fields = err.fields ?? {}
      const mapped = collectErrors({
        title: fields.title,
        version_label: fields.version_label ?? fields.versionLabel,
        file: fields.file,
      })
      setErrors(mapped)
      if (Object.keys(mapped).length === 0 || err.message) {
        if (Object.keys(mapped).length === 0) setFormError(err.message)
      }
    } finally {
      setUploading(false)
    }
  }

  async function handleActivate(docTitle, version) {
    setPendingVersionId(version.id)
    setActionError(null)
    setActionMessage(null)
    try {
      await activatePolicyVersion(version.id)
      setActionMessage(`Activated "${docTitle}" (${version.version_label}).`)
      await loadDocuments()
    } catch (err) {
      setActionError(err.message)
    } finally {
      setPendingVersionId(null)
    }
  }

  async function handleWithdraw() {
    const { docTitle, version } = withdrawing
    setPendingVersionId(version.id)
    setActionError(null)
    setActionMessage(null)
    try {
      await deactivatePolicyVersion(version.id)
      setActionMessage(`Withdrew "${docTitle}" (${version.version_label}).`)
      await loadDocuments()
    } catch (err) {
      setActionError(err.message)
    } finally {
      setPendingVersionId(null)
      setWithdrawing(null)
    }
  }

  async function handleReindex(docTitle, version) {
    setPendingVersionId(version.id)
    setActionError(null)
    setActionMessage(null)
    try {
      await reindexPolicyVersion(version.id)
      setActionMessage(`Re-queued indexing for "${docTitle}" (${version.version_label}).`)
      await loadDocuments()
    } catch (err) {
      setActionError(err.message)
    } finally {
      setPendingVersionId(null)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/admin" className="text-sm text-primary underline underline-offset-4">
            Back to administration
          </Link>
          <h1 className="mt-2 text-2xl">Policy documents</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload municipal policy PDFs or Word documents, monitor indexing progress, and choose
            which indexed version is active for AI retrieval.
          </p>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={loadDocuments}>
          <RefreshCwIcon aria-hidden="true" data-icon="inline-start" />
          Refresh
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Upload policy version</CardTitle>
          <CardDescription>
            Enter an existing document title to upload a new version, or enter a new title to create
            a document.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form ref={formRef} onSubmit={handleUpload} noValidate className="flex flex-col gap-4">
            {formError ? (
              <Alert variant="danger" role="alert">
                <CircleAlertIcon aria-hidden="true" />
                <AlertDescription>{formError}</AlertDescription>
              </Alert>
            ) : null}
            {uploadSuccess ? (
              <Alert variant="success" role="status">
                <CheckCircle2Icon aria-hidden="true" />
                <AlertDescription>{uploadSuccess}</AlertDescription>
              </Alert>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-2">
              <TextField
                label="Document title"
                name="title"
                maxLength={300}
                value={title}
                onChange={(event) => {
                  setTitle(event.target.value)
                  setErrors((prev) => ({ ...prev, title: undefined }))
                }}
                description="Up to 300 characters."
                error={errors.title}
                required
              />
              <TextField
                label="Version label"
                name="version_label"
                maxLength={50}
                value={versionLabel}
                onChange={(event) => {
                  setVersionLabel(event.target.value)
                  setErrors((prev) => ({ ...prev, version_label: undefined }))
                }}
                description="For example, v1.0 or 2026-01."
                error={errors.version_label}
                required
              />
            </div>

            <Field data-invalid={errors.file ? true : undefined}>
              <FieldLabel htmlFor={fileInputId}>Policy file (PDF or DOCX)</FieldLabel>
              <input
                id={fileInputId}
                ref={fileInputRef}
                name="file"
                type="file"
                accept={POLICY_ACCEPT}
                onChange={handleFileChange}
                className="sr-only"
                aria-invalid={errors.file ? true : undefined}
                aria-describedby={`${fileInputId}-hint${errors.file ? ` ${fileInputId}-error` : ''}`}
              />
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <UploadIcon aria-hidden="true" data-icon="inline-start" />
                  {file ? 'Replace file' : 'Choose PDF or DOCX'}
                </Button>
                {file ? (
                  <div className="flex items-center gap-2 rounded-md border bg-muted/40 px-3 py-1.5 text-sm">
                    <FileTextIcon aria-hidden="true" className="size-4 shrink-0 text-primary" />
                    <span className="max-w-xs truncate font-medium">{file.name}</span>
                    <span className="text-muted-foreground">({formatSize(file.size)})</span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-xs"
                      aria-label={`Remove ${file.name}`}
                      onClick={() => setFile(null)}
                    >
                      <XIcon aria-hidden="true" />
                    </Button>
                  </div>
                ) : null}
              </div>
              <FieldDescription id={`${fileInputId}-hint`}>
                PDF or Word (.docx) up to 100 MB. Multi-page PDFs are split automatically for
                indexing.
              </FieldDescription>
              {errors.file ? (
                <FieldError id={`${fileInputId}-error`}>{errors.file}</FieldError>
              ) : null}
            </Field>

            <div>
              <Button type="submit" disabled={uploading}>
                {uploading ? <Spinner aria-hidden="true" role="presentation" /> : null}
                {uploading ? 'Uploading…' : 'Upload policy'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <section aria-labelledby="policy-library-heading" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="policy-library-heading" className="text-lg">
            Policy library
          </h2>
          {hasInProgressVersion ? (
            <span className="inline-flex items-center gap-2 text-sm text-muted-foreground">
              <Spinner aria-hidden="true" role="presentation" className="size-3.5" />
              Checking indexing progress every 5 seconds…
            </span>
          ) : null}
        </div>

        {actionError ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{actionError}</AlertDescription>
          </Alert>
        ) : null}
        {actionMessage ? (
          <Alert variant="success" role="status">
            <CheckCircle2Icon aria-hidden="true" />
            <AlertDescription>{actionMessage}</AlertDescription>
          </Alert>
        ) : null}

        {loadError && !documents ? (
          <ErrorState
            error={loadError}
            title="Policy documents could not be loaded"
            onRetry={loadDocuments}
          />
        ) : null}

        {!loadError && documents === null ? (
          <LoadingState label="Loading policy documents" />
        ) : null}

        {documents && documents.length === 0 ? (
          <EmptyState
            title="No policy documents yet"
            description="Upload your first municipal policy PDF or Word document above to begin indexing."
          />
        ) : null}

        {documents && documents.length > 0 ? (
          <div className="flex flex-col gap-4">
            {documents.map((doc) => {
              const versions = doc.versions ?? []
              const activeVersion = versions.find((v) => v.is_active)
              return (
                <Card key={doc.id}>
                  <CardHeader>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <CardTitle>{doc.title}</CardTitle>
                        <CardDescription>
                          {versions.length} {versions.length === 1 ? 'version' : 'versions'}
                          {doc.created_at ? ` · Added ${formatDateTime(doc.created_at)}` : ''}
                        </CardDescription>
                      </div>
                      {activeVersion ? (
                        <Badge variant="default">Active: {activeVersion.version_label}</Badge>
                      ) : (
                        <Badge variant="outline">No active version</Badge>
                      )}
                    </div>
                  </CardHeader>
                  <CardContent>
                    {versions.length === 0 ? (
                      <p className="text-sm text-muted-foreground">No versions uploaded yet.</p>
                    ) : (
                      <ul className="flex flex-col divide-y rounded-lg border">
                        {versions.map((version) => {
                          const isBusy = pendingVersionId === version.id
                          return (
                            <li
                              key={version.id}
                              className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between"
                            >
                              <div className="flex min-w-0 flex-col gap-1.5">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-medium">{version.version_label}</span>
                                  <PolicyStatusBadge status={version.status} />
                                  {version.is_active ? (
                                    <Badge variant="default">Active</Badge>
                                  ) : null}
                                </div>
                                <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                                  {version.size_bytes != null ? (
                                    <span>Size: {formatSize(version.size_bytes)}</span>
                                  ) : null}
                                  {version.created_at ? (
                                    <span>Uploaded {formatDateTime(version.created_at)}</span>
                                  ) : null}
                                  {version.embedding_model ? (
                                    <span>Embedding: {version.embedding_model}</span>
                                  ) : null}
                                  {version.indexed_at ? (
                                    <span>Indexed {formatDateTime(version.indexed_at)}</span>
                                  ) : null}
                                </div>
                                {version.status === 'failed' && version.error ? (
                                  <Alert variant="danger" className="mt-1 py-2" role="alert">
                                    <CircleAlertIcon aria-hidden="true" />
                                    <AlertDescription className="text-xs">
                                      {version.error}
                                    </AlertDescription>
                                  </Alert>
                                ) : null}
                              </div>

                              <div className="flex shrink-0 flex-wrap items-center gap-2">
                                {version.status === 'indexed' && !version.is_active ? (
                                  <Button
                                    type="button"
                                    size="sm"
                                    disabled={pendingVersionId !== null}
                                    onClick={() => handleActivate(doc.title, version)}
                                  >
                                    {isBusy ? (
                                      <Spinner aria-hidden="true" role="presentation" />
                                    ) : null}
                                    Activate
                                  </Button>
                                ) : null}
                                {version.is_active ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    disabled={pendingVersionId !== null}
                                    onClick={() => setWithdrawing({ docTitle: doc.title, version })}
                                  >
                                    Withdraw
                                  </Button>
                                ) : null}
                                {version.status === 'failed' ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    disabled={pendingVersionId !== null}
                                    onClick={() => handleReindex(doc.title, version)}
                                  >
                                    {isBusy ? (
                                      <Spinner aria-hidden="true" role="presentation" />
                                    ) : (
                                      <RotateCcwIcon aria-hidden="true" data-icon="inline-start" />
                                    )}
                                    Retry indexing
                                  </Button>
                                ) : null}
                              </div>
                            </li>
                          )
                        })}
                      </ul>
                    )}
                  </CardContent>
                </Card>
              )
            })}
          </div>
        ) : null}
      </section>

      <ConfirmDialog
        open={withdrawing !== null}
        onOpenChange={(open) => (open ? null : setWithdrawing(null))}
        title="Withdraw this policy?"
        description="The AI agents will stop using it. You can activate it again later."
        confirmLabel="Withdraw policy"
        destructive
        pending={pendingVersionId !== null}
        onConfirm={handleWithdraw}
      />
    </div>
  )
}
