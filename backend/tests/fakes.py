"""A stand-in for Sarvam, so tests never use the network or spend credits."""

from collections.abc import Sequence

from app.processing import schemas as s
from app.processing.sarvam_client import SarvamError


class FakeSarvam:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.error: SarvamError | None = None
        self.photo = s.PhotoFindings(
            issue_category="pothole", summary="A deep hole in the road.", severity_hint="severe"
        )
        self.transcript = s.TranscriptResult(
            transcript="There is a big hole in the road near the market",
            language_code="en-IN",
            language_probability=0.99,
            usage=s.Usage(service="speech", model="saaras:v4"),
        )
        self.document = s.DocumentResult(
            text="A drain is overflowing.",
            page_count=1,
            language="en-IN",
            usage=s.Usage(service="document"),
        )

    def _go(self, name: str) -> None:
        self.calls.append(name)
        if self.error is not None:
            raise self.error

    def transcribe(
        self, audio: bytes, *, filename: str, content_type: str, duration_seconds: float | None
    ) -> s.TranscriptResult:
        self._go("transcribe")
        return self.transcript

    def parse_document(self, data: bytes, *, filename: str, content_type: str) -> s.DocumentResult:
        self._go("parse_document")
        return self.document

    def describe_photo(
        self, jpeg: bytes, *, categories: Sequence[str], model: str | None = None
    ) -> s.PhotoResult:
        self._go("describe_photo")
        return s.PhotoResult(
            findings=self.photo, usage=s.Usage(service="vision", model="fake-vision")
        )
