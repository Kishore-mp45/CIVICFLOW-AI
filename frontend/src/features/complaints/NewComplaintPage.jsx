import { CircleAlertIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { fetchCategories, submitComplaint } from '@/api/complaints'
import { SelectField } from '@/components/common/SelectField'
import { Spinner } from '@/components/ui/spinner'
import { LocationPicker } from '@/components/map/LocationPicker'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { Textarea } from '@/components/ui/textarea'
import { AttachmentSection } from '@/features/complaints/AttachmentSection'
import { VoiceRecorder } from '@/features/complaints/VoiceRecorder'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import { MAX_DESCRIPTION, UPLOAD_LIMITS, checkFiles, kindOf } from '@/utils/uploadLimits'

const SECTION = 'flex flex-col gap-5 rounded-lg border bg-card p-5 sm:p-6'
const { image, audio, document: paper } = UPLOAD_LIMITS

const ATTACHMENTS = [
  {
    kind: 'image',
    id: 'photos',
    title: 'Photos',
    label: 'Photos of the problem (optional)',
    buttonLabel: 'Add photos',
    accept: '.jpg,.jpeg,.png,.webp',
    multiple: true,
    hint: `Up to ${image.max} photos (JPG, PNG or WebP). Do not include other people's faces or personal details.`,
  },
  {
    kind: 'document',
    id: 'documents',
    title: 'Documents',
    label: 'Supporting documents (optional)',
    buttonLabel: 'Add documents',
    accept: '.pdf,.docx,.txt,.md',
    multiple: true,
    hint: `Up to ${paper.max} documents (PDF, Word, TXT or MD). Do not include other people's personal details.`,
  },
  {
    kind: 'audio',
    id: 'recording',
    title: 'Voice recording',
    label: 'Say what is wrong (optional)',
    buttonLabel: 'Add a recording file',
    accept: '.mp3,.wav,.m4a,.webm',
    multiple: false,
    playable: true,
    hint: `${audio.max} recording, up to ${audio.maxSeconds / 60} minutes. Record it now, or add a file (MP3, WAV, M4A or WebM).`,
  },
]

/**
 * The form for reporting a problem. One idempotency key is kept for the whole attempt, so
 * pressing the button twice, or retrying after a dropped connection, makes only one complaint.
 */
export default function NewComplaintPage() {
  usePageTitle('Report a problem')
  const navigate = useNavigate()
  const attemptKey = useRef(crypto.randomUUID())

  const [description, setDescription] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [files, setFiles] = useState([])
  const [location, setLocation] = useState(null)
  const [categories, setCategories] = useState([])
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [recording, setRecording] = useState(false)
  const [consent, setConsent] = useState(false)
  const formRef = useRef(null)
  useFocusFirstError(formRef, errors)

  useEffect(() => {
    fetchCategories()
      .then(setCategories)
      .catch(() => setCategories([])) // the category is optional, so the form still works
  }, [])

  function addFiles(kind, chosen) {
    const next = [...files, ...chosen]
    const problem = chosen.some((file) => kindOf(file) !== kind)
      ? 'That file type does not belong here.'
      : checkFiles(next)
    if (problem) return setErrors((e) => ({ ...e, files: { kind, message: problem } }))
    setErrors((e) => ({ ...e, files: undefined, description: undefined }))
    setFiles(next)
  }

  function removeFile(file) {
    setFiles((current) => current.filter((item) => item !== file))
    // A file-limit message is about the files as they were; it no longer applies.
    setErrors((e) => ({ ...e, files: undefined }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError(null)
    if (recording) return setFormError('Stop the recording before sending.')
    const found = {}
    if (!description.trim() && files.length === 0) {
      found.description = 'Describe the problem, or add a photo, recording or document.'
    }
    if (!location) found.location = 'Place the pin on the map to show where the problem is.'
    if (!consent) found.consent = 'Agree to the privacy notice before sending.'
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSubmitting(true)
    try {
      const created = await submitComplaint(
        {
          fields: {
            description: description.trim(),
            latitude: location.latitude,
            longitude: location.longitude,
            location_source: location.source,
            location_accuracy_m: location.accuracy,
            address_text: location.addressText?.trim() || '',
            suggested_category_id: categoryId,
            privacy_consent: 'true',
          },
          files,
        },
        attemptKey.current,
      )
      navigate(`/citizen/complaints/${created.id}`, { state: { justSent: true } })
    } catch (error) {
      const fields = error.fields ?? {}
      setErrors({
        description: fields.description,
        files: fields.files ? { kind: null, message: fields.files } : undefined,
        location: fields.location ?? fields.latitude ?? fields.longitude,
        consent: fields.privacy_consent,
      })
      if (Object.keys(fields).length === 0) setFormError(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl">Report a problem</h1>
        <p className="mt-1 text-muted-foreground">
          Tell us what is wrong and where. You get a reference number to follow it.
        </p>
      </div>
      <form ref={formRef} onSubmit={handleSubmit} noValidate className="flex flex-col gap-6">
        {formError ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        <div className={SECTION}>
          <h2 className="text-lg">What happened</h2>
          <Field data-invalid={errors.description ? true : undefined}>
            <FieldLabel htmlFor="description">What is the problem?</FieldLabel>
            <Textarea
              id="description"
              name="description"
              rows={5}
              maxLength={MAX_DESCRIPTION}
              value={description}
              onChange={(event) => {
                setDescription(event.target.value)
                setErrors((e) => ({ ...e, description: undefined }))
              }}
              aria-invalid={errors.description ? true : undefined}
              aria-describedby="description-hint"
            />
            <FieldDescription id="description-hint">
              Say what you see and where. You can write in any language. {description.length}/
              {MAX_DESCRIPTION}
            </FieldDescription>
            {errors.description ? <FieldError>{errors.description}</FieldError> : null}
          </Field>

          <SelectField
            label="Type of problem (optional)"
            options={categories.map((c) => ({ value: String(c.id), label: c.name }))}
            value={categoryId}
            onValueChange={setCategoryId}
            placeholder="Not sure"
            description="This is only a suggestion. Staff confirm the type."
          />
        </div>

        {ATTACHMENTS.map(({ kind, ...section }) => (
          <AttachmentSection
            key={kind}
            {...section}
            files={files.filter((file) => kindOf(file) === kind)}
            onAdd={(chosen) => addFiles(kind, chosen)}
            onRemove={removeFile}
            error={errors.files?.kind === kind ? errors.files.message : undefined}
          >
            {kind === 'audio' ? (
              <VoiceRecorder
                // Starts afresh when a recording is added or removed, so an old microphone
                // message does not stay on screen.
                key={files.some((file) => kindOf(file) === 'audio') ? 'has-audio' : 'no-audio'}
                onRecorded={(file) => addFiles(kind, [file])}
                onRecordingChange={setRecording}
                disabled={files.some((file) => kindOf(file) === 'audio')}
              />
            ) : null}
          </AttachmentSection>
        ))}

        {errors.files && !errors.files.kind ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{errors.files.message}</AlertDescription>
          </Alert>
        ) : null}

        <div className={SECTION}>
          <LocationPicker
            value={location}
            onChange={(next) => {
              setLocation(next)
              setErrors((e) => ({ ...e, location: undefined }))
            }}
            error={errors.location}
          />
        </div>

        <div className={SECTION}>
          <h2 className="text-lg">Your privacy</h2>
          <p id="privacy-notice" className="text-sm text-muted-foreground">
            Outside AI services process what you send: Sarvam reads speech, documents and photos,
            and Groq reads the text. The location may be looked up on OpenStreetMap services.
            Municipal staff see your complaint. Attached files are due to be deleted 180 days after
            it is finished.
          </p>
          <Field data-invalid={errors.consent ? true : undefined}>
            <label className="flex min-h-11 items-center gap-3">
              <input
                type="checkbox"
                className="size-5 accent-primary"
                checked={consent}
                onChange={(event) => {
                  setConsent(event.target.checked)
                  setErrors((e) => ({ ...e, consent: undefined }))
                }}
                aria-describedby="privacy-notice"
                aria-invalid={errors.consent ? true : undefined}
              />
              I agree to this use of my complaint.
            </label>
            {errors.consent ? <FieldError>{errors.consent}</FieldError> : null}
          </Field>
        </div>

        <Button type="submit" size="lg" disabled={submitting}>
          {submitting ? <Spinner aria-hidden="true" role="presentation" /> : null}
          {submitting ? 'Sending…' : 'Send complaint'}
        </Button>
      </form>
    </div>
  )
}
