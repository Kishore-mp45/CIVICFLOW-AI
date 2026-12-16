"""The shapes that processing produces. Everything downstream reads these, never Sarvam's own
formats, so the rest of the system does not know which service read a file."""

from typing import Any, Literal

from pydantic import BaseModel, Field

# The languages the system supports for speech (PC-15, chosen by the owner on 2026-12-16).
# Documents and photos are not limited by this list; only the detected speech language is checked.
SUPPORTED_LANGUAGES: dict[str, str] = {
    "ta-IN": "Tamil",
    "en-IN": "English",
    "hi-IN": "Hindi",
    "ml-IN": "Malayalam",
    "te-IN": "Telugu",
}

# Quality flags that can be attached to a part of the unified input.
FLAG_BLURRED = "blurred"
FLAG_DARK = "dark"
FLAG_UNRELATED = "unrelated_to_civic_issue"
FLAG_PEOPLE = "people_visible"
FLAG_EMPTY_TRANSCRIPT = "empty_transcript"
FLAG_SHORT_TRANSCRIPT = "short_transcript"
FLAG_UNSUPPORTED_LANGUAGE = "unsupported_language"
FLAG_LOW_LANGUAGE_CONFIDENCE = "low_language_confidence"
FLAG_NO_TEXT = "no_text_found"
FLAG_PARTIAL = "some_pages_failed"
FLAG_FAILED = "processing_failed"


class Usage(BaseModel):
    """What one Sarvam call consumed. Recorded for cost tracking, never shown to citizens."""

    service: Literal["speech", "document", "vision"]
    model: str | None = None
    duration_ms: int = 0
    seconds_of_audio: float | None = None
    pages: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    attempts: int = 1


class TranscriptResult(BaseModel):
    transcript: str
    language_code: str | None = None
    language_probability: float | None = None
    usage: Usage


class DocumentResult(BaseModel):
    text: str
    page_count: int = 0
    pages_failed: int = 0
    language: str | None = None
    # Markdown of each page in order (index 0 is page 1). Empty when the result has no page data.
    pages: list[str] = Field(default_factory=list)
    usage: Usage


class PhotoFindings(BaseModel):
    """What a photo shows. `issue_category` is only a hint: the Complaint Agent decides."""

    issue_category: str
    summary: str
    visible_text: str = ""
    hazards: list[str] = Field(default_factory=list)
    severity_hint: Literal["minor", "moderate", "severe", "unclear"] = "unclear"
    blurred: bool = False
    dark: bool = False
    people_visible: bool = False


class PhotoResult(BaseModel):
    findings: PhotoFindings
    usage: Usage


class UnifiedPart(BaseModel):
    """One piece of the complaint, in plain form. Citizen text and every file become parts."""

    kind: Literal["text", "image_findings", "transcript", "document_text"]
    file_id: int | None = None  # None for the citizen's typed text
    content: str
    data: dict[str, Any] | None = None
    language: str | None = None
    quality_flags: list[str] = Field(default_factory=list)
    processor: str


class UnifiedComplaintInput(BaseModel):
    """The one structure the agents read, whatever the original file types were."""

    complaint_id: int
    reference: str
    parts: list[UnifiedPart]

    @property
    def has_usable_content(self) -> bool:
        return any(part.content.strip() for part in self.parts)
