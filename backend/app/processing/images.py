"""Getting a photo ready to send for reading.

Decoding and re-encoding with OpenCV does three useful things at once: it applies the camera's
rotation, it drops all metadata (including the GPS position the phone recorded), and it makes the
photo a sensible size. The complaint's location is always the pin the citizen confirmed, never
anything hidden inside a photo.

OpenCV is used only to prepare the photo. It makes no judgment about what the photo shows.
"""

import struct
from dataclasses import dataclass

import cv2
import numpy as np

MAX_SIDE = 1600
JPEG_QUALITY = 85
MAX_PIXELS = 50_000_000  # about 7000 x 7000. Larger images are refused before decoding.


class ImageProblemError(ValueError):
    """The photo cannot be used. The message is safe to show to the citizen."""


@dataclass(frozen=True)
class PreparedImage:
    jpeg: bytes
    width: int
    height: int
    original_width: int
    original_height: int


def image_size(data: bytes) -> tuple[int, int] | None:
    """Width and height read from the file header alone, without decoding the picture."""
    try:
        if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
            width, height = struct.unpack(">II", data[16:24])
            return width, height
        if data.startswith(b"\xff\xd8"):
            return _jpeg_size(data)
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return _webp_size(data)
    except (struct.error, IndexError):
        return None
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    position = 2
    while position + 9 < len(data):
        if data[position] != 0xFF:
            position += 1
            continue
        marker = data[position + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
            position += 1 if marker == 0xFF else 2
            continue
        length = struct.unpack(">H", data[position + 2 : position + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[position + 5 : position + 9])
            return width, height
        position += 2 + length
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    kind = data[12:16]
    if kind == b"VP8X":
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if kind == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if kind == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def prepare_photo(data: bytes) -> PreparedImage:
    """Return a clean, resized JPEG of the photo, or raise ImageProblemError."""
    size = image_size(data)
    if size is not None and size[0] * size[1] > MAX_PIXELS:
        raise ImageProblemError("This photo is too large to process. Please send a smaller one.")

    picture = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if picture is None or picture.size == 0:
        raise ImageProblemError("This photo could not be opened. Please try another file.")
    height, width = picture.shape[:2]
    if width * height > MAX_PIXELS:
        raise ImageProblemError("This photo is too large to process. Please send a smaller one.")

    longest = max(width, height)
    if longest > MAX_SIDE:
        scale = MAX_SIDE / longest
        picture = cv2.resize(
            picture, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA
        )
    out_height, out_width = picture.shape[:2]
    ok, encoded = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise ImageProblemError("This photo could not be prepared. Please try another file.")
    return PreparedImage(
        jpeg=encoded.tobytes(),
        width=out_width,
        height=out_height,
        original_width=width,
        original_height=height,
    )
