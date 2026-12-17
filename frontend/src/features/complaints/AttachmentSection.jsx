import { PaperclipIcon, XIcon } from 'lucide-react'
import { useEffect, useMemo, useRef } from 'react'

import { Button } from '@/components/ui/button'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { formatSize } from '@/utils/uploadLimits'

function Playback({ file }) {
  const url = useMemo(() => URL.createObjectURL?.(file), [file])
  useEffect(() => () => URL.revokeObjectURL?.(url), [url])
  return url ? (
    <audio controls src={url} aria-label={`Play ${file.name}`} className="w-full" />
  ) : null
}

/** One kind of attachment: its own file button, list and error. */
export function AttachmentSection({
  id,
  title,
  label,
  buttonLabel,
  accept,
  multiple,
  hint,
  files,
  onAdd,
  onRemove,
  error,
  playable,
  children,
}) {
  const inputRef = useRef(null)
  return (
    <div className="flex flex-col gap-5 rounded-2xl border bg-card p-5 shadow-card sm:p-6">
      <h2 className="text-lg">{title}</h2>
      <Field data-invalid={error ? true : undefined}>
        <FieldLabel htmlFor={id}>{label}</FieldLabel>
        <input
          id={id}
          ref={inputRef}
          type="file"
          multiple={multiple}
          accept={accept}
          onChange={(event) => {
            const chosen = Array.from(event.target.files)
            event.target.value = ''
            onAdd(chosen)
          }}
          className="sr-only"
          aria-describedby={`${id}-hint`}
        />
        <div className="flex flex-wrap items-start gap-3">
          {children}
          <Button type="button" variant="outline" onClick={() => inputRef.current?.click()}>
            <PaperclipIcon aria-hidden="true" data-icon="inline-start" />
            {buttonLabel}
          </Button>
        </div>
        <FieldDescription id={`${id}-hint`}>{hint}</FieldDescription>
        {files.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {files.map((file, index) => (
              <li
                key={`${file.name}-${index}`}
                className="flex flex-col gap-1 rounded-md border bg-card px-3 py-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate">
                    {file.name}{' '}
                    <span className="text-sm text-muted-foreground">({formatSize(file.size)})</span>
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${file.name}`}
                    onClick={() => onRemove(file)}
                  >
                    <XIcon aria-hidden="true" />
                  </Button>
                </div>
                {playable ? <Playback file={file} /> : null}
              </li>
            ))}
          </ul>
        ) : null}
        {error ? <FieldError>{error}</FieldError> : null}
      </Field>
    </div>
  )
}
