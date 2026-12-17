# Multimodal processing

Status: Phase 5. Implemented and tested, including against the real Sarvam service.

A complaint can arrive as typed text, photos, a voice recording, PDFs or Word files. Processing
turns all of it into one structure (`UnifiedComplaintInput`), so the agents never need to know
what the original files were or which service read them.

## The flow

```
Citizen submits  ->  API checks and stores files, saves the complaint and a job together
                 ->  Worker claims the job  ->  reads each file with Sarvam  ->  saves the results
                 ->  Complaint stays PROCESSING until the agents (Phase 8/9) take over
```

- **Submission is fast and safe.** The API answers as soon as the complaint is saved. If anything
  fails, the stored files are deleted again. Sending the same form twice (same `Idempotency-Key`)
  returns the first complaint (FR-10, EC-26).
- **The worker is a separate process:** `uv run python -m app.worker` from `backend/`. It needs
  `SARVAM_API_KEY` in `.env`, stops cleanly on Ctrl+C, and removes uploads that no record refers to
  after an hour.
- **The queue is a PostgreSQL table.** Two workers never take the same job, a failed job is retried
  with a growing delay (30 s, 60 s, ...) up to 3 attempts, and a job whose worker died is taken over
  after its lock expires (5 minutes).

## What reads what (Sarvam AI)

| Input | Local step | Sarvam service | Stored as |
|---|---|---|---|
| Typed text | Clean up spacing and Unicode | none | the complaint's description |
| Photo | Fix rotation, remove all metadata (including GPS), shrink to 1600 px, re-encode as JPEG | Chat API with `glm5.3-flash`, answering a fixed JSON schema | `image_findings`: summary, hazards, severity hint, visible text, flags |
| Voice | Read the length from the file header | Speech to Text `saaras:v4`: one request up to 30 s, a batch job for longer clips | `transcript` with detected language |
| PDF, Word, scans | Safety checks, page count | Document AI Parse (includes OCR) | `document_text` as Markdown |

The complaint's location is always the pin the citizen confirmed, never anything inside a photo.

### Why `glm5.3-flash` for photos

Compared on 2026-12-16 with six openly licensed photos (pothole, garbage, overflowing drain,
damaged street light, water leak, and a cat as the "not a civic issue" control), at temperature 0:

| Model | Right category | Valid JSON | Typical time |
|---|---|---|---|
| **glm5.3-flash** | **5 of 6** | **6 of 6** | **about 2 s** |
| deepseekv4.1-flash-1017 | 4 of 6 | 6 of 6 | 1.5 to 3.6 s |
| qwen38-27b | 3 of 6 | 5 of 6 | about 1.5 s |
| gemma4 | 2 of 6 | 3 of 6 | up to 20 s |

**Limits of this test:** six photos is a small sample and mostly European scenes. The one miss for
the winner was a bent pole wrapped in tape, which it called "other". Repeat the comparison on real
local photos before relying on it, with `uv run python scripts/compare_photo_models.py --photos <folder>`.
Change the choice with `SARVAM_VISION_MODEL`. The category in the findings is only a hint; the
Complaint Agent decides.

### Languages (PC-15)

Speech is supported in **Tamil, English, Hindi, Malayalam and Telugu**. All five were recognised
with full confidence from synthetic speech. A recording detected as any other language is kept but
flagged `unsupported_language`. Document AI and photos are not limited to these languages.

## Rules for uploads (PC-14, accepted 2026-12-16)

| | Allowed | Limit |
|---|---|---|
| Photos | JPEG, PNG, WebP | 5 files, 10 MB each, at most 50 megapixels |
| Recording | MP3, WAV, M4A, WebM (audio only) | 1 file, 25 MB, 5 minutes |
| Documents | PDF, Word (.docx), TXT, MD (UTF-8) | 2 files, 20 MB each, PDF at most 20 pages |
| Text | | 5,000 characters |

A file is judged by what it really is (its first bytes), never by its name or the type the browser
claims. Refused with a plain reason: empty, unsupported or disguised files, a name that disagrees
with the real type, damaged files, password-protected PDFs, PDFs with JavaScript, launch actions or
embedded files, Word files with macros or an absurd unpacked size, recordings whose length cannot be
read, and anything over a limit. All limits are settings (`MAX_*` in `.env`).

TXT and MD files are read by the application itself (the first 20,000 characters). Policy
documents must still be PDF or DOCX. Video is not supported.

## What Sarvam does, and what it does not

| Sarvam does | Done elsewhere |
|---|---|
| Speech to text, with language detection | Checking file type, size, duration and page count (Python) |
| Reading PDF and DOCX, including OCR of scans | Removing photo metadata and resizing (OpenCV) |
| Describing complaint photos | Reading TXT and MD, tidying typed text (Python) |
| | Understanding the text: category, location clues, priority inputs (the agent LLM on Groq) |
| | Finding places and jurisdiction (OpenStreetMap, PostGIS) |

Text is not translated: the agents read it in its original language. There is no separate form
input other than the web form.

## Quality flags

Attached to a result and shown to staff, never used to reject a complaint on their own:
`blurred`, `dark`, `people_visible`, `unrelated_to_civic_issue`, `empty_transcript`,
`short_transcript`, `unsupported_language`, `low_language_confidence`, `no_text_found`,
`some_pages_failed`, `processing_failed`.

## When things go wrong

| Situation | What happens |
|---|---|
| One file cannot be read (Sarvam refuses it, or the photo is corrupt) | That file is marked `processing_failed`; the others are still read |
| Sarvam is busy, overloaded or unreachable | The client retries with waits, then the whole job is retried later |
| Sarvam credits are used up, or the key is wrong | The job stops at once (retrying cannot help) and the complaint goes to staff review. The log says which |
| Nothing readable at all (no text, empty transcript, every file failed) | The complaint moves to `UNDER_REVIEW` and a review task is opened |
| The citizen withdraws while it is being processed | Processing stops and nothing more is saved (EC-22) |
| The worker stops half way | The job is picked up again. Files that already have a result are not read twice |
| The worker is not running at all | Complaints are still accepted and wait in the queue |

## Privacy and cost

- Photos have their metadata removed before they leave the system. No account details are sent.
- Sarvam keeps data for the period set in its workspace settings. Set Model APIs to **No retention**
  before using real data; Document AI keeps files for 45 days by default unless an enterprise
  agreement says otherwise. Whether Sarvam trains on customer data needs written confirmation
  (open decision PC-16). **Use only fictional complaints until that is settled.**
- Each call records its usage (audio seconds, pages, tokens) in the result and the log. Rough cost
  with the listed prices: a photo is a few paise, a minute of speech about 50 paise, a page about 50 paise.

## Not done yet

- Address search (geocoding) and the jurisdiction lookup (Phase 6). The form uses a map pin, the
  device's location, or typed coordinates.
- The agents that classify and route the complaint (Phase 8), and the checkpointed workflow (Phase 9).
- Video (FR-17, future) and malware scanning of uploads (AD-14).
- Detecting the language of typed text.
