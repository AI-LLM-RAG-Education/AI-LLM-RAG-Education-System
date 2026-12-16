"""M2.2 - PDF fallback parsing using PyMuPDF.

Used when the primary parser (Docling, see docling_parser.py) fails or
returns no usable content for a PDF.

The output follows the same structure as docling_parser.parse_document():

    {
        "document_name": "Unit 3 IoT.pdf",
        "elements": [
            {"type": "Paragraph", "text": "...", "page_number": [1],
             "docling_level": 0},
            {"type": "Table", "page_number": [2], "columns": [...],
             "rows": [[...]], "docling_level": 0},
        ],
        # extra keys (ignored by code that only reads the Docling keys)
        "parser": "pymupdf",
        "pages": [{"page_number": 1, "is_empty": False, "ocr_used": False}],
    }
"""

import logging
from statistics import median
from pathlib import Path

import pymupdf

logger = logging.getLogger(__name__)

# A page with fewer non-whitespace characters than this is treated as
# having no extractable text (probably a scanned / image-only page).
MIN_TEXT_CHARS = 20


class PDFFallbackError(Exception):
    """Raised when a PDF is corrupted, unreadable or encrypted."""


def _clean(text):
    """Collapse all whitespace (newlines, tabs, repeats) into single spaces."""
    return " ".join(text.split())


def _char_count(text):
    """Number of non-whitespace characters."""
    return len("".join(text.split()))


def render_page(page, dpi=300):
    """Render a PDF page as an image (pixmap)."""
    return page.get_pixmap(dpi=dpi)


def extract_page_text(page):
    """Return the embedded (selectable) text of one page."""
    return page.get_text("text").strip()


def detect_empty_pages(doc, min_chars=MIN_TEXT_CHARS):
    """Return 1-based numbers of pages without enough extractable text."""
    return [
        page.number + 1
        for page in doc
        if _char_count(extract_page_text(page)) < min_chars
    ]


def extract_tables(page):
    """
    Extract tables from a page.

    Returns a list of tables in the same shape as the Docling parser:
    {"columns": [...], "rows": [[...]], "bbox": Rect}.
    The first table row is used as the column header.
    Returns [] if no table is found or detection fails.
    """
    try:
        found = page.find_tables().tables
    except Exception as error:  # table detection is best effort
        logger.warning(
            "Table detection failed on page %s: %s", page.number + 1, error
        )
        return []

    tables = []
    for table in found:
        grid = [
            ["" if cell is None else _clean(str(cell)) for cell in row]
            for row in table.extract()
        ]
        if not grid:
            continue

        if all(len(row) == len(grid[0]) for row in grid):
            column_widths = []
            table_rows = getattr(table, "rows", [])

            for column_index in range(len(grid[0])):
                widths = []
                for row in table_rows:
                    cells = getattr(row, "cells", [])
                    if column_index >= len(cells):
                        continue

                    cell = cells[column_index]
                    if cell is None:
                        continue

                    try:
                        width = float(cell[2]) - float(cell[0])
                    except (TypeError, ValueError, IndexError):
                        continue

                    if width > 0:
                        widths.append(width)

                column_widths.append(median(widths) if widths else None)

            populated_widths = [
                width
                for column_index, width in enumerate(column_widths)
                if width is not None
                and any(row[column_index] for row in grid)
            ]

            if populated_widths:
                typical_width = median(populated_widths)
                narrow_empty_columns = {
                    column_index
                    for column_index, width in enumerate(column_widths)
                    if width is not None
                    and width < typical_width * 0.1
                    and all(not row[column_index] for row in grid)
                }

                if narrow_empty_columns:
                    grid = [
                        [
                            value
                            for column_index, value in enumerate(row)
                            if column_index not in narrow_empty_columns
                        ]
                        for row in grid
                    ]

        tables.append(
            {
                "columns": grid[0],
                "rows": grid[1:],
                "bbox": pymupdf.Rect(table.bbox),
            }
        )
    return tables


def _text_blocks(page, textpage=None, skip_rects=()):
    """
    Return the cleaned text blocks of a page in reading order.

    Blocks whose centre lies inside one of skip_rects (for example a table)
    are left out so table text is not duplicated as paragraphs.
    """
    blocks = page.get_text("blocks", sort=True, textpage=textpage)
    result = []
    for x0, y0, x1, y1, text, _block_no, block_type in blocks:
        if block_type != 0:  # 0 = text block, 1 = image block
            continue
        text = _clean(text)
        if not text:
            continue
        centre = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if any(rect.contains(centre) for rect in skip_rects):
            continue
        result.append(text)
    return result


def extract_with_ocr(page, language="eng", dpi=300):
    """
    OCR one page with Tesseract (through PyMuPDF).

    Returns a list of text blocks. Raises RuntimeError if OCR is not
    available (for example Tesseract is not installed).
    """
    try:
        textpage = page.get_textpage_ocr(language=language, dpi=dpi, full=True)
        return _text_blocks(page, textpage=textpage)
    except Exception as error:
        raise RuntimeError(
            "OCR failed. Is Tesseract installed and TESSDATA_PREFIX set? "
            f"({error})"
        ) from error


def _open_pdf(path):
    """Open a PDF and return the document, or raise a clear error."""
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Unsupported document format: {path.suffix}")

    try:
        doc = pymupdf.open(str(path))
    except Exception as error:  # empty, invalid or corrupted file
        raise PDFFallbackError(
            f"Invalid or corrupted PDF: {path} ({error})"
        ) from error

    if doc.needs_pass:
        doc.close()
        raise PDFFallbackError(f"Encrypted PDF: {path}")

    return doc


def parse_pdf_fallback(file_path, use_ocr=True, ocr_language="eng",
                       min_chars=MIN_TEXT_CHARS):
    """
    Parse a PDF with PyMuPDF and return Docling-compatible structured content.

    Args:
        file_path: Path to the PDF.
        use_ocr: Run Tesseract OCR on pages with too little embedded text.
        ocr_language: Tesseract language code.
        min_chars: Pages with fewer non-whitespace characters are "empty".

    Raises:
        FileNotFoundError: the file does not exist.
        ValueError: the file is not a .pdf.
        PDFFallbackError: the PDF is corrupted, unreadable or encrypted.
    """
    path = Path(file_path)
    doc = _open_pdf(path)

    elements = []
    pages = []

    with doc:
        for page in doc:
            page_number = page.number + 1  # PyMuPDF counts from 0
            tables = extract_tables(page)
            table_areas = [t["bbox"] for t in tables]

            paragraphs = _text_blocks(page, skip_rects=table_areas)
            ocr_used = False

            # Not enough embedded text (and no table) -> try OCR
            embedded_chars = _char_count(extract_page_text(page))
            if embedded_chars < min_chars and not tables and use_ocr:
                try:
                    ocr_paragraphs = extract_with_ocr(
                        page, language=ocr_language
                    )
                    if _char_count(" ".join(ocr_paragraphs)) >= min_chars:
                        paragraphs = ocr_paragraphs
                        ocr_used = True
                except RuntimeError as error:
                    logger.warning("Page %s: %s", page_number, error)

            for text in paragraphs:
                elements.append(
                    {
                        "type": "Paragraph",
                        "text": text,
                        "page_number": [page_number],
                        "docling_level": 0,
                        "ocr_used": ocr_used,
                    }
                )

            for table in tables:
                elements.append(
                    {
                        "type": "Table",
                        "page_number": [page_number],
                        "columns": table["columns"],
                        "rows": table["rows"],
                        "docling_level": 0,
                    }
                )

            has_content = bool(paragraphs) or bool(tables)
            pages.append(
                {
                    "page_number": page_number,
                    "is_empty": not has_content,
                    "ocr_used": ocr_used,
                }
            )

    return {
        "document_name": path.name,
        "parser": "pymupdf",
        "elements": elements,
        "pages": pages,
    }