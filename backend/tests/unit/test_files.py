import io
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest
from pypdf import PdfWriter

from app.processing.images import prepare_photo
from app.processing.text import normalize_text
from app.support.files.storage import LocalFileStorage
from app.support.files.validation import IncomingFile, UploadProblemError, check_files
from tests.conftest import make_settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
settings = make_settings()


def photo(width: int = 200, height: int = 100, ext: str = ".jpg") -> bytes:
    return cv2.imencode(ext, np.full((height, width, 3), 120, dtype=np.uint8))[1].tobytes()


def check(*files: tuple[str, bytes]):
    return check_files([IncomingFile(n, d) for n, d in files], settings)


def refused(code: str, *files: tuple[str, bytes]) -> None:
    with pytest.raises(UploadProblemError) as error:
        check(*files)
    assert error.value.code == code


def test_real_files_are_accepted_with_their_length_or_pages() -> None:
    audio = (FIXTURES / "audio" / "en-IN.mp3").read_bytes()
    m4a = (FIXTURES / "audio" / "pothole_en.m4a").read_bytes()
    pdf = (FIXTURES / "docs" / "complaint_en.pdf").read_bytes()
    docx = (FIXTURES / "docs" / "complaint_en.docx").read_bytes()
    out = check(
        ("a.jpg", photo()),
        ("b.png", photo(ext=".png")),
        ("c.webp", photo(ext=".webp")),
        ("voice.mp3", audio),
        ("d.pdf", pdf),
        ("e.docx", docx),
    )
    assert [f.type.media_kind for f in out] == [
        "image",
        "image",
        "image",
        "audio",
        "document",
        "document",
    ]
    assert 3 < out[3].duration_seconds < 4.5 and out[4].page_count == 1
    assert 3 < check(("v.m4a", m4a))[0].duration_seconds < 4.5


@pytest.mark.parametrize(
    ("code", "name", "data"),
    [
        ("empty_file", "a.jpg", b""),
        ("unsupported_type", "virus.jpg", b"MZ\x90\x00 this is a program, not a photo"),
        ("type_mismatch", "recording.mp3", photo()),
        ("corrupt_file", "broken.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 50),
    ],
)
def test_bad_files_are_refused_with_a_reason(code: str, name: str, data: bytes) -> None:
    refused(code, (name, data))


def test_limits_are_enforced() -> None:
    refused("too_many_files", *[(f"{i}.jpg", photo()) for i in range(6)])
    refused("too_large", ("big.jpg", photo() + b"\0" * (11 * 1024 * 1024)))


def test_long_recordings_are_refused() -> None:
    wav = io.BytesIO()
    import wave

    with wave.open(wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 8000 * 400)  # 400 seconds
    refused("too_long", ("long.wav", wav.getvalue()))


def test_dangerous_documents_are_refused() -> None:
    writer = PdfWriter()
    for _ in range(21):
        writer.add_blank_page(100, 100)
    many = io.BytesIO()
    writer.write(many)
    refused("too_many_pages", ("many.pdf", many.getvalue()))

    locked = PdfWriter()
    locked.add_blank_page(100, 100)
    locked.encrypt("secret")
    out = io.BytesIO()
    locked.write(out)
    refused("encrypted", ("locked.pdf", out.getvalue()))

    pdf = (FIXTURES / "docs" / "complaint_en.pdf").read_bytes()
    refused("active_content", ("js.pdf", pdf + b"\n<< /S /JavaScript /JS (app.alert(1)) >>"))

    docx = io.BytesIO((FIXTURES / "docs" / "complaint_en.docx").read_bytes())
    with zipfile.ZipFile(docx, "a") as z:
        z.writestr("word/vbaProject.bin", b"macro")
    refused("active_content", ("macro.docx", docx.getvalue()))


def test_storage_refuses_names_that_escape_its_folder(tmp_path: Path) -> None:
    store = LocalFileStorage(tmp_path)
    store.save("complaints/2026/12/abc.jpg", b"x")
    assert store.read("complaints/2026/12/abc.jpg") == b"x"
    store.delete("complaints/2026/12/abc.jpg")
    for bad in ("../outside.jpg", "/etc/passwd", "a/../../b", "C:/x"):
        with pytest.raises(ValueError):
            store.save(bad, b"x")


def test_photos_are_shrunk_and_unreadable_ones_refused() -> None:
    prepared = prepare_photo(photo(3000, 2000))
    assert max(prepared.width, prepared.height) == 1600 and prepared.original_width == 3000
    with pytest.raises(ValueError):
        prepare_photo(b"\xff\xd8\xff garbage")


def test_text_is_cleaned() -> None:
    assert (
        normalize_text("  Big\x00  hole \r\n\r\n\r\n\r\nnear   market ")
        == "Big hole\n\nnear market"
    )
