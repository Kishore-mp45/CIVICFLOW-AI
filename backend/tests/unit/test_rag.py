"""Fusion, chunking, keyword tokenizing and page splitting (P7-T03, P7-T06, P7-T08)."""

import io
import json
import zipfile

from app.processing.sarvam_client import _read_document_zip
from app.support.rag.bm25 import BM25Index, tokenize
from app.support.rag.chunking import PageContent, chunk_pages
from app.support.rag.fusion import reciprocal_rank_fusion


def test_rrf_matches_a_hand_calculation() -> None:
    fused = reciprocal_rank_fusion([[1, 2], [2, 3]])
    assert [cid for cid, _ in fused] == [2, 1, 3]  # 2 is in both; 3 is only in the second
    assert fused[0][1] == 1 / 62 + 1 / 61


def test_chunks_keep_headings_tables_and_pages() -> None:
    chunks = chunk_pages(
        [
            PageContent(1, "# Roads\n\nPatch potholes."),
            PageContent(2, "## Times\n\n| Tier | Hours |\n| --- | --- |\n| high | 6 |"),
        ]
    )
    assert [(c.heading_path, c.page_start) for c in chunks] == [("Roads", 1), ("Roads > Times", 2)]
    assert "| high | 6 |" in chunks[1].text
    assert chunk_pages([PageContent(None, "No fixed pages.")])[0].page_start is None


def test_indian_language_words_stay_whole_and_filler_words_are_ignored() -> None:
    assert tokenize("சாக்கடை पानी വെള്ളം") == ["சாக்கடை", "पानी", "വെള്ളം"]
    index = BM25Index()
    index.build([(1, "the drain is blocked"), (2, "street lamp"), (3, "garbage bin")])
    assert index.search("what is the passport fee") == []
    assert [m.chunk_id for m in index.search("blocked drain")] == [1]


def test_page_text_comes_from_the_per_page_results() -> None:
    def archive(markdown: str) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as out:
            out.writestr("a.pdf/a.md", markdown)
            for number, title in ((1, "One"), (2, "Two")):
                block = {"layout_tag": "section-title", "reading_order": 1, "text": title}
                out.writestr(
                    f"a.pdf/metadata/page_{number:03}.json", json.dumps({"blocks": [block]})
                )
        return buffer.getvalue()

    pages = _read_document_zip(archive("## One\n\n---\n\n## Two"))[4]
    assert [page.strip() for page in pages] == ["## One", "## Two"]
    # A horizontal rule inside the document breaks the split, so the page files are used.
    assert _read_document_zip(archive("## One\n\n---\n\nx\n\n---\n\n## Two"))[4] == [
        "## One",
        "## Two",
    ]


def _numbered_pdf(count: int) -> bytes:
    """A PDF whose page n is n * 100 points wide, so a page can be told apart by its width."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for number in range(1, count + 1):
        writer.add_blank_page(width=number * 100, height=100)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_selected_pages_keep_their_original_numbers() -> None:
    from pypdf import PdfReader

    from app.support.rag.ingestion import split_selected_pages

    slices = split_selected_pages(_numbered_pdf(8), [7, 2, 3, 2, 8], batch_size=2)

    # Sorted, no repeats, cut into slices of at most 2 pages, each with its source numbers.
    assert [numbers for numbers, _ in slices] == [[2, 3], [7, 8]]
    widths = [
        [float(page.mediabox.width) for page in PdfReader(io.BytesIO(data)).pages]
        for _, data in slices
    ]
    assert widths == [[200.0, 300.0], [700.0, 800.0]]


def test_selecting_a_page_that_does_not_exist_is_refused() -> None:
    import pytest

    from app.support.rag.ingestion import split_selected_pages

    with pytest.raises(ValueError, match=r"\[9\].*8-page"):
        split_selected_pages(_numbered_pdf(8), [2, 9])


def test_chunks_never_join_pages_that_were_skipped_between() -> None:
    from app.support.rag.ingestion import chunk_page_runs

    chunks = chunk_page_runs(
        [
            PageContent(4, "# Water\n\nReport leaks."),
            PageContent(5, "More about water."),
            PageContent(34, "# Roads\n\nPatch potholes."),
        ]
    )
    assert [(c.page_start, c.page_end) for c in chunks] == [(4, 5), (34, 34)]
    assert [c.chunk_index for c in chunks] == [0, 1]


def test_model_written_photo_descriptions_are_removed() -> None:
    from app.support.rag.ingestion import strip_picture_descriptions

    text = "## Rules\n\nFill potholes in 2 days.\nThe image shows a road with a pothole. Chennai.\n\nNext."
    assert strip_picture_descriptions(text) == "## Rules\n\nFill potholes in 2 days.\n\n\nNext."
