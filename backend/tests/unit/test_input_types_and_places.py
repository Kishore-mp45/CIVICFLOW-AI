"""WebM, text files, and rating of nearby places."""

import struct

import pytest

from app.support.files import audio
from app.support.files.validation import IncomingFile, UploadProblemError, check_files
from app.support.gis.places import Place, rate_places
from tests.conftest import make_settings


def element(identifier: bytes, body: bytes) -> bytes:
    return identifier + bytes([0x80 | len(body)]) + body


def webm(cluster_ms: int, codec: bytes = b"A_OPUS") -> bytes:
    """A tiny recording with no stated length and unknown-size parents, as browsers make them."""
    unknown = b"\x01\xff\xff\xff\xff\xff\xff\xff"
    block = element(b"\xa3", b"\x81" + struct.pack(">h", 20) + b"\x00audio")
    return (
        element(b"\x1a\x45\xdf\xa3", element(b"\x86", codec))
        + b"\x18\x53\x80\x67"
        + unknown
        + b"\x1f\x43\xb6\x75"
        + unknown
        + element(b"\xe7", cluster_ms.to_bytes(2, "big"))
        + block
    )


def test_webm_and_text_files_are_accepted() -> None:
    checked = check_files(
        [
            IncomingFile("note.webm", webm(3000)),
            IncomingFile("note.txt", "குப்பை உள்ளது".encode()),
            IncomingFile("note.md", b"# Broken streetlight"),
        ],
        make_settings(),
    )

    assert [c.type.content_type for c in checked] == ["audio/webm", "text/plain", "text/markdown"]
    assert checked[0].duration_seconds == pytest.approx(3.02)
    assert audio.webm_duration(b"\x1a\x45\xdf\xa3") is None


@pytest.mark.parametrize(
    "incoming",
    [
        IncomingFile("clip.webm", webm(3000, codec=b"V_VP8")),
        IncomingFile("program.txt", b"MZ\x00\x00"),
        IncomingFile("notes.csv", b"a,b"),
    ],
)
def test_video_binary_and_other_files_are_refused(incoming: IncomingFile) -> None:
    with pytest.raises(UploadProblemError):
        check_files([incoming], make_settings())


@pytest.mark.parametrize(
    ("places", "expected"),
    [
        ([Place("school", "A", 60)], "high"),
        ([Place("hospital", "B", 200)], "medium"),
        ([Place("bus_stop", "", 40)], "medium"),
        ([Place("bus_stop", "", 180)], "none"),
        ([], "none"),
    ],
)
def test_nearby_places_are_rated(places: list[Place], expected: str) -> None:
    assert rate_places(places) == expected
