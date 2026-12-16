"""Structure-aware Markdown chunking for municipal policy documents (P7-T03)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class PageContent:
    """Extracted Markdown for one 1-based page; no number when the source has no fixed pages."""

    page_number: int | None
    markdown: str


@dataclass(frozen=True)
class ChunkDraft:
    """One chunk ready to be stored as a PolicyChunk row and embedded."""

    chunk_index: int
    text: str
    heading_path: str | None
    section: str | None
    page_start: int | None
    page_end: int | None
    token_count: int


@dataclass(frozen=True)
class _ParsedBlock:
    kind: Literal["heading", "paragraph", "table", "code"]
    text: str
    page_number: int | None
    heading_level: int = 0
    heading_title: str = ""


@dataclass(frozen=True)
class _Unit:
    text: str
    page_number: int | None
    is_table: bool = False


def count_tokens(text: str) -> int:
    """Deterministic whitespace token count used for chunk sizing and overlap."""
    return len(text.split())


def _is_table_start(lines: list[str], idx: int) -> bool:
    line = lines[idx].strip()
    if not line:
        return False
    if line.startswith("|"):
        return True
    return bool("|" in line and idx + 1 < len(lines) and _TABLE_SEP_RE.match(lines[idx + 1]))


def _parse_page_blocks(page: PageContent) -> list[_ParsedBlock]:
    lines = page.markdown.splitlines()
    blocks: list[_ParsedBlock] = []
    idx = 0
    n = len(lines)

    while idx < n:
        line = lines[idx]
        if not line.strip():
            idx += 1
            continue

        fence_match = _FENCE_RE.match(line)
        if fence_match:
            fence = fence_match.group(1)
            fence_char = fence[0]
            fence_len = len(fence)
            code_lines = [line]
            idx += 1
            while idx < n:
                code_lines.append(lines[idx])
                stripped = lines[idx].strip()
                if stripped.startswith(fence_char * fence_len) and stripped == fence_char * len(
                    stripped
                ):
                    idx += 1
                    break
                idx += 1
            blocks.append(
                _ParsedBlock(kind="code", text="\n".join(code_lines), page_number=page.page_number)
            )
            continue

        heading_match = _HEADING_RE.match(line.strip())
        if heading_match:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            blocks.append(
                _ParsedBlock(
                    kind="heading",
                    text=line.strip(),
                    page_number=page.page_number,
                    heading_level=level,
                    heading_title=title,
                )
            )
            idx += 1
            continue

        if _is_table_start(lines, idx):
            table_lines = [lines[idx].rstrip()]
            idx += 1
            while idx < n:
                nxt = lines[idx].strip()
                if not nxt:
                    break
                if _HEADING_RE.match(nxt) or _FENCE_RE.match(lines[idx]):
                    break
                if nxt.startswith("|") or "|" in nxt:
                    table_lines.append(lines[idx].rstrip())
                    idx += 1
                else:
                    break
            blocks.append(
                _ParsedBlock(
                    kind="table", text="\n".join(table_lines), page_number=page.page_number
                )
            )
            continue

        para_lines = [line.rstrip()]
        idx += 1
        while idx < n:
            nxt = lines[idx]
            stripped = nxt.strip()
            if not stripped:
                break
            if _HEADING_RE.match(stripped) or _FENCE_RE.match(nxt) or _is_table_start(lines, idx):
                break
            para_lines.append(nxt.rstrip())
            idx += 1
        blocks.append(
            _ParsedBlock(kind="paragraph", text="\n".join(para_lines), page_number=page.page_number)
        )

    return blocks


def _split_oversized_text(text: str, page_number: int | None, max_tokens: int) -> list[_Unit]:
    """Split a single oversized paragraph/code block into sentence/word units within max_tokens."""
    if count_tokens(text) <= max_tokens:
        return [_Unit(text=text, page_number=page_number)]

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    units: list[_Unit] = []
    current_parts: list[str] = []
    current_tokens = 0

    for sentence in sentences:
        s_tokens = count_tokens(sentence)
        if s_tokens > max_tokens:
            if current_parts:
                units.append(_Unit(text=" ".join(current_parts), page_number=page_number))
                current_parts = []
                current_tokens = 0
            words = sentence.split()
            for start in range(0, len(words), max_tokens):
                units.append(
                    _Unit(text=" ".join(words[start : start + max_tokens]), page_number=page_number)
                )
            continue

        if current_parts and current_tokens + s_tokens > max_tokens:
            units.append(_Unit(text=" ".join(current_parts), page_number=page_number))
            current_parts = [sentence]
            current_tokens = s_tokens
        else:
            current_parts.append(sentence)
            current_tokens += s_tokens

    if current_parts:
        units.append(_Unit(text=" ".join(current_parts), page_number=page_number))
    return units


def _split_table_block(text: str, page_number: int | None, max_tokens: int) -> list[_Unit]:
    """Keep a Markdown table whole when <= max_tokens; otherwise split by rows with header."""
    if count_tokens(text) <= max_tokens:
        return [_Unit(text=text, page_number=page_number, is_table=True)]

    lines = text.splitlines()
    has_header = len(lines) >= 3 and _TABLE_SEP_RE.match(lines[1]) is not None
    header_lines = lines[:2] if has_header else []
    body_lines = lines[2:] if has_header else lines
    header_tokens = count_tokens("\n".join(header_lines))

    # If the header itself doesn't leave room for rows, fall back to splitting without repeating.
    if header_lines and header_tokens >= max_tokens:
        header_lines = []
        body_lines = lines
        header_tokens = 0

    units: list[_Unit] = []
    current_rows: list[str] = []
    current_tokens = header_tokens

    for row in body_lines:
        row_tokens = count_tokens(row)
        if header_tokens + row_tokens > max_tokens:
            if current_rows:
                chunk_lines = [*header_lines, *current_rows]
                units.append(
                    _Unit(text="\n".join(chunk_lines), page_number=page_number, is_table=True)
                )
                current_rows = []
                current_tokens = header_tokens
            units.extend(_split_oversized_text(row, page_number, max_tokens))
            continue

        if current_rows and current_tokens + row_tokens > max_tokens:
            chunk_lines = [*header_lines, *current_rows]
            units.append(_Unit(text="\n".join(chunk_lines), page_number=page_number, is_table=True))
            current_rows = [row]
            current_tokens = header_tokens + row_tokens
        else:
            current_rows.append(row)
            current_tokens += row_tokens

    if current_rows:
        chunk_lines = [*header_lines, *current_rows]
        units.append(_Unit(text="\n".join(chunk_lines), page_number=page_number, is_table=True))
    return units


def _tail_overlap_units(units: Sequence[_Unit], overlap_tokens: int) -> list[_Unit]:
    """Build trailing overlap units (<= overlap_tokens) preserving page numbers."""
    if overlap_tokens <= 0 or not units:
        return []
    # Do not slice inside a table; carry the whole table only if it fits within overlap_tokens.
    last = units[-1]
    if last.is_table:
        return [last] if count_tokens(last.text) <= overlap_tokens else []

    word_pages: list[tuple[str, int | None]] = []
    for unit in units:
        if unit.is_table:
            word_pages.clear()
            continue
        for word in unit.text.split():
            word_pages.append((word, unit.page_number))

    if not word_pages:
        return []

    tail = word_pages[-overlap_tokens:]
    grouped: list[_Unit] = []
    cur_page = tail[0][1]
    cur_words: list[str] = []
    for word, page_no in tail:
        if page_no != cur_page:
            grouped.append(_Unit(text=" ".join(cur_words), page_number=cur_page))
            cur_page = page_no
            cur_words = [word]
        else:
            cur_words.append(word)
    if cur_words:
        grouped.append(_Unit(text=" ".join(cur_words), page_number=cur_page))
    return grouped


def chunk_pages(
    pages: Sequence[PageContent],
    *,
    max_tokens: int = 512,
    overlap_tokens: int = 64,
) -> list[ChunkDraft]:
    """Split page-tagged Markdown into structure-aware overlapping chunks."""
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if overlap_tokens < 0:
        raise ValueError("overlap_tokens must be non-negative")
    effective_overlap = min(overlap_tokens, max_tokens - 1) if max_tokens > 1 else 0

    heading_stack: list[tuple[int, str]] = []
    pending_heading: _ParsedBlock | None = None
    sections: list[tuple[str | None, str | None, list[_ParsedBlock]]] = []
    current_heading_path: str | None = None
    current_section: str | None = None
    current_blocks: list[_ParsedBlock] = []

    for page in pages:
        if not page.markdown.strip():
            continue
        for block in _parse_page_blocks(page):
            if block.kind == "heading":
                if current_blocks:
                    sections.append((current_heading_path, current_section, current_blocks))
                    current_blocks = []
                while heading_stack and heading_stack[-1][0] >= block.heading_level:
                    heading_stack.pop()
                heading_stack.append((block.heading_level, block.heading_title))
                current_heading_path = " > ".join(title for _, title in heading_stack)
                current_section = block.heading_title
                pending_heading = block
            else:
                if pending_heading is not None:
                    current_blocks.append(pending_heading)
                    pending_heading = None
                current_blocks.append(block)

    if current_blocks:
        sections.append((current_heading_path, current_section, current_blocks))
    elif pending_heading is not None and not sections:
        # Document consisted solely of a heading without body blocks.
        sections.append((current_heading_path, current_section, [pending_heading]))

    drafts: list[ChunkDraft] = []
    for heading_path, section, sec_blocks in sections:
        units: list[_Unit] = []
        for block in sec_blocks:
            if block.kind == "table":
                units.extend(_split_table_block(block.text, block.page_number, max_tokens))
            else:
                units.extend(_split_oversized_text(block.text, block.page_number, max_tokens))

        if not units:
            continue

        chunk_units: list[_Unit] = []
        chunk_tokens = 0
        has_non_overlap = False

        def _emit(
            to_emit: Sequence[_Unit],
            sec_heading_path: str | None = heading_path,
            sec_name: str | None = section,
        ) -> None:
            text = "\n\n".join(u.text for u in to_emit).strip()
            if not text:
                return
            pages_in_chunk = [u.page_number for u in to_emit if u.page_number is not None]
            drafts.append(
                ChunkDraft(
                    chunk_index=len(drafts),
                    text=text,
                    heading_path=sec_heading_path,
                    section=sec_name,
                    page_start=min(pages_in_chunk, default=None),
                    page_end=max(pages_in_chunk, default=None),
                    token_count=count_tokens(text),
                )
            )

        for unit in units:
            u_tokens = count_tokens(unit.text)
            if chunk_units and chunk_tokens + u_tokens > max_tokens:
                if has_non_overlap:
                    _emit(chunk_units)
                    overlap = _tail_overlap_units(chunk_units, effective_overlap)
                    overlap_tok = sum(count_tokens(u.text) for u in overlap)
                    if overlap and overlap_tok + u_tokens <= max_tokens:
                        chunk_units = [*overlap, unit]
                        chunk_tokens = overlap_tok + u_tokens
                    else:
                        chunk_units = [unit]
                        chunk_tokens = u_tokens
                    has_non_overlap = True
                else:
                    chunk_units = [unit]
                    chunk_tokens = u_tokens
                    has_non_overlap = True
            else:
                chunk_units.append(unit)
                chunk_tokens += u_tokens
                has_non_overlap = True

        if chunk_units and has_non_overlap:
            _emit(chunk_units)

    return drafts
