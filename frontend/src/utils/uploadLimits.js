/*
 * The upload limits, mirrored from the backend so people get feedback before sending.
 * The server checks everything again and has the final say. Keep these in step with
 * MAX_* in .env.example.
 */
const MB = 1024 * 1024

export const UPLOAD_LIMITS = {
  image: {
    label: 'photos',
    singular: 'photo',
    max: 5,
    maxBytes: 10 * MB,
    types: ['image/jpeg', 'image/png', 'image/webp'],
  },
  audio: {
    label: 'recordings',
    singular: 'recording',
    max: 1,
    maxBytes: 25 * MB,
    maxSeconds: 300,
    types: ['audio/mpeg', 'audio/wav', 'audio/x-wav', 'audio/mp4', 'audio/x-m4a', 'audio/webm'],
  },
  document: {
    label: 'documents',
    singular: 'document',
    max: 2,
    maxBytes: 20 * MB,
    types: [
      'application/pdf',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'text/plain',
      'text/markdown',
    ],
  },
}

export const MAX_DESCRIPTION = 5000
export const ACCEPT = '.jpg,.jpeg,.png,.webp,.mp3,.wav,.m4a,.webm,.pdf,.docx,.txt,.md'

const EXTENSION_KIND = {
  jpg: 'image',
  jpeg: 'image',
  png: 'image',
  webp: 'image',
  mp3: 'audio',
  wav: 'audio',
  m4a: 'audio',
  webm: 'audio',
  pdf: 'document',
  docx: 'document',
  txt: 'document',
  md: 'document',
}

export function kindOf(file) {
  return EXTENSION_KIND[file.name.split('.').pop()?.toLowerCase()] ?? null
}

/** Returns an error message for the list of files, or null if it looks fine. */
export function checkFiles(files) {
  const counts = { image: 0, audio: 0, document: 0 }
  for (const file of files) {
    const kind = kindOf(file)
    if (!kind) {
      return `${file.name} is not a supported file. Use a photo, a recording (MP3, WAV, M4A, WebM) or a document (PDF, Word, TXT, MD).`
    }
    const rule = UPLOAD_LIMITS[kind]
    counts[kind] += 1
    if (counts[kind] > rule.max) {
      return rule.max === 1
        ? `You can add only 1 ${rule.singular}.`
        : `You can add at most ${rule.max} ${rule.label}.`
    }
    if (file.size > rule.maxBytes) return `${file.name} is larger than ${rule.maxBytes / MB} MB.`
  }
  return null
}

export function formatSize(bytes) {
  return bytes >= MB
    ? `${(bytes / MB).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`
}
