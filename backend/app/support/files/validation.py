"""Checking uploads before anything is stored (FR-12, FR-13, EC-01 to EC-04).

A file is judged by what it really is (its first bytes), never by the name or type the browser
claims. Every refusal carries a message that is safe to show the citizen.
"""

import io
import re
import zipfile
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.core.config import Settings
from app.processing.images import MAX_PIXELS, image_size
from app.support.files import audio


class UploadProblemError(Exception):
    """An upload was refused. `message` can be shown to the citizen."""

    def __init__(self, message: str, *, code: str = "file_rejected") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class FileType:
    media_kind: str  # image, audio or document
    content_type: str
    extension: str


JPEG = FileType("image", "image/jpeg", ".jpg")
PNG = FileType("image", "image/png", ".png")
WEBP = FileType("image", "image/webp", ".webp")
MP3 = FileType("audio", "audio/mpeg", ".mp3")
WAV = FileType("audio", "audio/wav", ".wav")
M4A = FileType("audio", "audio/mp4", ".m4a")
WEBM = FileType("audio", "audio/webm", ".webm")
PDF = FileType("document", "application/pdf", ".pdf")
TXT = FileType("document", "text/plain", ".txt")
MD = FileType("document", "text/markdown", ".md")
DOCX = FileType(
    "document",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".docx",
)

# Names a user might legitimately give each type. A mismatch with the real type is refused.
_EXTENSIONS = {
    ".jpg": JPEG,
    ".jpeg": JPEG,
    ".png": PNG,
    ".webp": WEBP,
    ".mp3": MP3,
    ".wav": WAV,
    ".m4a": M4A,
    ".webm": WEBM,
    ".txt": TXT,
    ".md": MD,
    ".pdf": PDF,
    ".docx": DOCX,
}
_ACTIVE_PDF = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFile)\b")
_VIDEO_CODEC = re.compile(rb"V_(VP8|VP9|AV1|MPEG4|MPEGH|MPEG2)")
MAX_DOCX_UNPACKED = 100 * 1024 * 1024


@dataclass(frozen=True)
class IncomingFile:
    name: str
    data: bytes


@dataclass(frozen=True)
class CheckedFile:
    name: str
    data: bytes
    type: FileType
    duration_seconds: float | None = None
    page_count: int | None = None


def sniff(data: bytes) -> FileType | None:
    """What a file really is, from its first bytes."""
    if data[:3] == b"\xff\xd8\xff":
        return JPEG
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return PNG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return WAV
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return MP3
    if data[4:8] == b"ftyp":
        return M4A
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return WEBM
    if data[:5] == b"%PDF-":
        return PDF
    if data[:4] == b"PK\x03\x04":
        return DOCX  # confirmed to really be a Word file in _check_docx
    return None


def _plain_text(name: str, data: bytes) -> FileType | None:
    """Text files have no signature, so both the extension and the content must agree."""
    kind = {"txt": TXT, "md": MD}.get(name.rsplit(".", 1)[-1].lower())
    if kind is None or b"\x00" in data:
        return None
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    return kind


def _mb(megabytes: int) -> int:
    return megabytes * 1024 * 1024


def _check_docx(name: str, data: bytes) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise UploadProblemError(
            f"{name} is damaged and could not be opened.", code="corrupt_file"
        ) from error
    names = archive.namelist()
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise UploadProblemError(f"{name} is not a Word document.", code="unsupported_type")
    entries = archive.infolist()
    if len(entries) > 2000 or sum(e.file_size for e in entries) > MAX_DOCX_UNPACKED:
        raise UploadProblemError(
            f"{name} is unusually large inside. Please send a simpler file.", code="too_large"
        )
    content_types = archive.read("[Content_Types].xml").lower()
    if b"macroenabled" in content_types or any("vbaproject" in n.lower() for n in names):
        raise UploadProblemError(
            f"{name} contains macros, which are not allowed.", code="active_content"
        )


def _check_pdf(name: str, data: bytes, settings: Settings) -> int:
    if _ACTIVE_PDF.search(data):
        raise UploadProblemError(
            f"{name} contains active content, which is not allowed.", code="active_content"
        )
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UploadProblemError(
                f"{name} is password protected. Please remove the password.", code="encrypted"
            )
        pages = len(reader.pages)
    except UploadProblemError:
        raise
    except (PyPdfError, ValueError, KeyError, OSError, RecursionError) as error:
        raise UploadProblemError(
            f"{name} is damaged and could not be opened.", code="corrupt_file"
        ) from error
    if pages == 0:
        raise UploadProblemError(f"{name} has no pages.", code="empty_file")
    if pages > settings.max_document_pages:
        raise UploadProblemError(
            f"{name} has {pages} pages. The most allowed is {settings.max_document_pages}.",
            code="too_many_pages",
        )
    return pages


def check_files(files: list[IncomingFile], settings: Settings) -> list[CheckedFile]:
    """Check every upload. Raises UploadProblemError on the first problem."""
    limits = {
        "image": (settings.max_images, settings.max_image_mb, "photos"),
        "audio": (settings.max_audio_files, settings.max_audio_mb, "recordings"),
        "document": (settings.max_documents, settings.max_document_mb, "documents"),
    }
    counts = {"image": 0, "audio": 0, "document": 0}
    checked: list[CheckedFile] = []

    for incoming in files:
        name = incoming.name.replace("\\", "/").rsplit("/", 1)[-1][:120] or "file"
        data = incoming.data
        if not data:
            raise UploadProblemError(f"{name} is empty.", code="empty_file")
        kind = sniff(data) or _plain_text(name, data)
        if kind is None:
            raise UploadProblemError(
                f"{name} is not a supported file. Use a photo (JPEG, PNG, WebP), a recording "
                "(MP3, WAV, M4A, WebM) or a document (PDF, Word .docx, .txt, .md).",
                code="unsupported_type",
            )
        extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        claimed = _EXTENSIONS.get(extension)
        if claimed is not None and claimed.media_kind != kind.media_kind:
            raise UploadProblemError(
                f"{name} does not look like the type its name says.", code="type_mismatch"
            )

        maximum_count, maximum_mb, label = limits[kind.media_kind]
        counts[kind.media_kind] += 1
        if counts[kind.media_kind] > maximum_count:
            raise UploadProblemError(
                f"You can add at most {maximum_count} {label}.", code="too_many_files"
            )
        if len(data) > _mb(maximum_mb):
            raise UploadProblemError(f"{name} is larger than {maximum_mb} MB.", code="too_large")

        duration = pages = None
        if kind.media_kind == "image":
            size = image_size(data)
            if size is None:
                raise UploadProblemError(
                    f"{name} could not be read as a photo.", code="corrupt_file"
                )
            if size[0] * size[1] > MAX_PIXELS:
                raise UploadProblemError(
                    f"{name} is too large to process. Please send a smaller photo.",
                    code="too_large",
                )
        elif kind.media_kind == "audio":
            if kind is WEBM and _VIDEO_CODEC.search(data):
                raise UploadProblemError(
                    f"{name} is a video. Please send a sound recording.", code="unsupported_type"
                )
            reader = {
                ".wav": audio.wav_duration,
                ".mp3": audio.mp3_duration,
                ".m4a": audio.mp4_duration,
                ".webm": audio.webm_duration,
            }[kind.extension]
            duration = reader(data)
            if duration is None or duration <= 0:
                raise UploadProblemError(
                    f"{name} could not be read as a recording.", code="corrupt_file"
                )
            if duration > settings.max_audio_seconds:
                raise UploadProblemError(
                    f"{name} is {round(duration)} seconds long. The most allowed is "
                    f"{settings.max_audio_seconds // 60} minutes.",
                    code="too_long",
                )
        elif kind is PDF:
            pages = _check_pdf(name, data, settings)
        elif kind is DOCX:
            _check_docx(name, data)
        checked.append(
            CheckedFile(
                name=name, data=data, type=kind, duration_seconds=duration, page_count=pages
            )
        )
    return checked
