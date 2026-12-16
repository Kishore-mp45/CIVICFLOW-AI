"""How long is a recording? Read from the file's own headers, with no extra libraries.

Returns None when the length cannot be worked out, and the upload is then refused.
"""

import struct
from collections.abc import Iterator

# MPEG audio layer III. Bitrates (kbit/s) for index 1 to 14, by MPEG version.
_MP3_BITRATES = {
    "1": [32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
    "2": [8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
}
_MP3_RATES = {"1": [44100, 48000, 32000], "2": [22050, 24000, 16000], "2.5": [11025, 12000, 8000]}
_VERSIONS = {3: "1", 2: "2", 0: "2.5"}  # the two header bits that say which MPEG version


def wav_duration(data: bytes) -> float | None:
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    position, byte_rate = 12, None
    while position + 8 <= len(data):
        chunk, size = (
            data[position : position + 4],
            struct.unpack("<I", data[position + 4 : position + 8])[0],
        )
        body = position + 8
        if chunk == b"fmt " and size >= 16:
            byte_rate = struct.unpack("<I", data[body + 8 : body + 12])[0]
        elif chunk == b"data":
            available = len(data) - body
            length = available if size in (0, 0xFFFFFFFF) or size > available else size
            return float(length / byte_rate) if byte_rate else None
        position = body + size + (size & 1)
    return None


def mp3_duration(data: bytes) -> float | None:
    start = 0
    if data[:3] == b"ID3" and len(data) >= 10:
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        start = 10 + size
    index = start
    while index + 4 < len(data):
        if data[index] == 0xFF and (data[index + 1] & 0xE0) == 0xE0:
            header = struct.unpack(">I", data[index : index + 4])[0]
            version = _VERSIONS.get((header >> 19) & 3)
            layer, bitrate_index, rate_index = (
                (header >> 17) & 3,
                (header >> 12) & 15,
                (header >> 10) & 3,
            )
            if version and layer == 1 and 0 < bitrate_index < 15 and rate_index < 3:
                table = "1" if version == "1" else "2"
                bitrate = _MP3_BITRATES[table][bitrate_index - 1] * 1000
                sample_rate = _MP3_RATES[version][rate_index]
                per_frame = 1152 if version == "1" else 576
                mono = ((header >> 6) & 3) == 3
                side_info = (17 if mono else 32) if version == "1" else (9 if mono else 17)
                tag_at = index + 4 + side_info
                if data[tag_at : tag_at + 4] in (b"Xing", b"Info"):
                    flags = struct.unpack(">I", data[tag_at + 4 : tag_at + 8])[0]
                    if flags & 1:
                        frames = struct.unpack(">I", data[tag_at + 8 : tag_at + 12])[0]
                        return float(frames * per_frame / sample_rate)
                return float((len(data) - index) * 8 / bitrate)
        index += 1
    return None


def mp4_duration(data: bytes) -> float | None:
    """M4A files: read the movie header inside the 'moov' box."""

    def boxes(
        chunk: bytes, offset: int = 0, end: int | None = None
    ) -> Iterator[tuple[bytes, int, int]]:
        end = len(chunk) if end is None else end
        while offset + 8 <= end:
            size, kind = struct.unpack(">I4s", chunk[offset : offset + 8])
            header = 8
            if size == 1:
                size, header = struct.unpack(">Q", chunk[offset + 8 : offset + 16])[0], 16
            elif size == 0:
                size = end - offset
            if size < header:
                return
            yield kind, offset + header, offset + size
            offset += size

    for kind, body, end in boxes(data):
        if kind != b"moov":
            continue
        for inner, inner_body, _ in boxes(data, body, end):
            if inner == b"mvhd":
                if data[inner_body] == 1:
                    timescale, duration = struct.unpack(
                        ">IQ", data[inner_body + 20 : inner_body + 32]
                    )
                else:
                    timescale, duration = struct.unpack(
                        ">II", data[inner_body + 12 : inner_body + 20]
                    )
                return float(duration / timescale) if timescale else None
    return None
