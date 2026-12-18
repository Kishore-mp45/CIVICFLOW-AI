import { Badge } from '@/components/ui/badge'
import { TONE_CLASSES } from '@/utils/tones'

const KIND_LABELS = {
  image_findings: 'Image findings',
  transcript: 'Audio transcript',
  document_text: 'Document text',
}

const FLAG_LABELS = {
  blurred: 'Blurred photo',
  dark: 'Dark photo',
  unrelated_to_civic_issue: 'Not a civic issue',
  people_visible: 'People visible',
  empty_transcript: 'Nothing heard',
  short_transcript: 'Very short recording',
  unsupported_language: 'Unsupported language',
  low_language_confidence: 'Language uncertain',
  no_text_found: 'No text found',
  some_pages_failed: 'Some pages not read',
  processing_failed: 'Could not be read',
}

const LANGUAGES = {
  'ta-IN': 'Tamil',
  'en-IN': 'English',
  'hi-IN': 'Hindi',
  'ml-IN': 'Malayalam',
  'te-IN': 'Telugu',
}

const humanise = (code) =>
  String(code)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())

/** The readable parts of what was extracted. Model usage figures are not shown. */
function factsFor(item) {
  const data = item.data ?? {}
  const facts = []
  if (data.issue_category) facts.push(['Looks like', humanise(data.issue_category)])
  if (data.severity_hint && data.severity_hint !== 'unclear') {
    facts.push(['Severity in photo', humanise(data.severity_hint)])
  }
  if (data.hazards?.length) facts.push(['Hazards seen', data.hazards.join(', ')])
  if (typeof data.language_probability === 'number') {
    facts.push(['Language certainty', `${Math.round(data.language_probability * 100)}%`])
  }
  if (data.pages) facts.push(['Pages', data.pages])
  if (data.error) facts.push(['Reason', data.error])
  return facts
}

/** What was read out of the citizen's files, and which files have not been read. */
export function ExtractionList({ extractions, files }) {
  const byId = new Map(files.map((file) => [file.id, file]))
  const read = new Set(extractions.map((item) => item.file_id))
  const unread = files.filter((file) => file.purpose === 'complaint' && !read.has(file.id))

  if (extractions.length === 0 && unread.length === 0) {
    return <p className="text-sm text-muted-foreground">No files were attached to read.</p>
  }

  return (
    <ul className="flex flex-col">
      {extractions.map((item) => {
        const file = byId.get(item.file_id)
        const kind = KIND_LABELS[item.kind] ?? humanise(item.kind)
        const facts = factsFor(item)
        return (
          <li key={item.id} className="flex flex-col gap-2 border-t py-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-sans font-semibold break-all">
                {file ? `${kind}: ${file.original_name}` : kind}
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {item.language ? (
                  <Badge variant="outline">{LANGUAGES[item.language] ?? item.language}</Badge>
                ) : null}
                {(item.quality_flags ?? []).map((flag) => (
                  <Badge key={flag} className={TONE_CLASSES.warning}>
                    {FLAG_LABELS[flag] ?? humanise(flag)}
                  </Badge>
                ))}
              </div>
            </div>
            {item.content ? (
              <p tabIndex={0} className="max-h-60 overflow-y-auto break-words whitespace-pre-wrap">
                {item.content}
              </p>
            ) : null}
            {facts.length > 0 ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                {facts.map(([label, value]) => (
                  <div key={label} className="contents">
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
            <p className="text-xs text-muted-foreground">Read by {item.processor}</p>
          </li>
        )
      })}
      {unread.map((file) => (
        <li key={file.id} className="border-t py-3 text-sm text-muted-foreground">
          <span className="font-semibold break-all">{file.original_name}</span> has not been read
          yet.
        </li>
      ))}
    </ul>
  )
}
