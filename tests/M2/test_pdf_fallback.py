import shutil
from types import SimpleNamespace
from pathlib import Path

import pymupdf
import pytest

from app.ingestion.pdf_fallback import (
    PDFFallbackError,
    detect_empty_pages,
    extract_tables,
    parse_pdf_fallback,
)

REAL_PDF = "documents/notes/Unit 3 IoT.pdf"

TEXT_1 = "Introduction to Database Systems and relational models"
TEXT_2 = "Normalization removes redundancy from database tables"


def make_pdf(path, page_texts):
    """Create a PDF with one page per item (None = blank page)."""
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def normal_pdf(tmp_path):
    return make_pdf(tmp_path / "normal.pdf", [TEXT_1])


@pytest.fixture
def multi_pdf(tmp_path):
    return make_pdf(tmp_path / "multi.pdf", [TEXT_1, TEXT_2, "Third page about SQL queries and joins"])


# ---------- valid PDF and output structure ----------

def test_valid_pdf_text_extracted(normal_pdf):
    result = parse_pdf_fallback(normal_pdf)
    texts = [e["text"] for e in result["elements"]]
    assert TEXT_1 in texts


def test_output_structure_matches_docling(normal_pdf):
    result = parse_pdf_fallback(normal_pdf)

    assert result["document_name"] == "normal.pdf"
    assert result["parser"] == "pymupdf"
    assert isinstance(result["elements"], list)

    for element in result["elements"]:
        assert element["type"] in {"Paragraph", "Table"}
        assert isinstance(element["page_number"], list)
        assert "docling_level" in element
        if element["type"] == "Paragraph":
            assert "text" in element


# ---------- page numbering ----------

def test_multiple_pages_numbers_preserved(multi_pdf):
    result = parse_pdf_fallback(multi_pdf)
    assert [p["page_number"] for p in result["pages"]] == [1, 2, 3]


def test_elements_carry_correct_page_number(multi_pdf):
    result = parse_pdf_fallback(multi_pdf)
    by_text = {e["text"]: e["page_number"] for e in result["elements"]}
    assert by_text[TEXT_1] == [1]
    assert by_text[TEXT_2] == [2]


def test_page_numbers_kept_after_blank_page(tmp_path):
    pdf = make_pdf(tmp_path / "gap.pdf", [TEXT_1, None, TEXT_2])
    result = parse_pdf_fallback(pdf, use_ocr=False)
    by_text = {e["text"]: e["page_number"] for e in result["elements"]}
    assert by_text[TEXT_2] == [3]  # not 2, even though page 2 is blank


# ---------- empty pages / no extractable text ----------

def test_empty_page_detected(tmp_path):
    pdf = make_pdf(tmp_path / "gap.pdf", [TEXT_1, None, TEXT_2])
    with pymupdf.open(str(pdf)) as doc:
        assert detect_empty_pages(doc) == [2]

    result = parse_pdf_fallback(pdf, use_ocr=False)
    flags = {p["page_number"]: p["is_empty"] for p in result["pages"]}
    assert flags == {1: False, 2: True, 3: False}


def test_pdf_with_no_extractable_text(tmp_path):
    pdf = make_pdf(tmp_path / "blank.pdf", [None, None])
    result = parse_pdf_fallback(pdf, use_ocr=False)
    assert result["elements"] == []
    assert all(p["is_empty"] for p in result["pages"])


# ---------- tables ----------

def test_table_extracted(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    x0, y0, width, height = 72, 120, 100, 30
    for i in range(4):  # horizontal lines
        y = y0 + i * height
        page.draw_line((x0, y), (x0 + 3 * width, y))
    for j in range(4):  # vertical lines
        x = x0 + j * width
        page.draw_line((x, y0), (x, y0 + 3 * height))
    for i in range(3):
        for j in range(3):
            page.insert_text((x0 + j * width + 5, y0 + i * height + 20), f"R{i}C{j}")
    path = tmp_path / "table.pdf"
    doc.save(str(path))
    doc.close()

    result = parse_pdf_fallback(path, use_ocr=False)
    tables = [e for e in result["elements"] if e["type"] == "Table"]

    assert len(tables) == 1
    assert tables[0]["page_number"] == [1]
    assert tables[0]["columns"] == ["R0C0", "R0C1", "R0C2"]
    assert tables[0]["rows"][0] == ["R1C0", "R1C1", "R1C2"]


def make_table_page(grid, column_widths):
    rows = []
    for row_index, _ in enumerate(grid):
        y0 = row_index * 10
        x0 = 0
        cells = []
        for width in column_widths:
            cells.append((x0, y0, x0 + width, y0 + 10))
            x0 += width
        rows.append(SimpleNamespace(cells=cells))

    table = SimpleNamespace(
        bbox=(0, 0, sum(column_widths), len(grid) * 10),
        rows=rows,
        extract=lambda: grid,
    )
    return SimpleNamespace(
        number=0,
        find_tables=lambda: SimpleNamespace(tables=[table]),
    )


def test_extract_tables_removes_narrow_empty_columns():
    grid = [
        ["R0C0", "", "R0C1", "", "R0C2"],
        ["R1C0", "", "R1C1", "", "R1C2"],
        ["R2C0", "", "R2C1", "", "R2C2"],
    ]
    page = make_table_page(grid, [100, 2, 100, 2, 100])

    tables = extract_tables(page)

    assert tables[0]["columns"] == ["R0C0", "R0C1", "R0C2"]
    assert tables[0]["rows"] == [
        ["R1C0", "R1C1", "R1C2"],
        ["R2C0", "R2C1", "R2C2"],
    ]
    assert tables[0]["bbox"] == pymupdf.Rect(0, 0, 304, 30)


def test_extract_tables_preserves_normal_width_empty_column():
    grid = [
        ["R0C0", "", "R0C2"],
        ["R1C0", "", "R1C2"],
    ]
    page = make_table_page(grid, [100, 100, 100])

    tables = extract_tables(page)

    assert tables[0]["columns"] == ["R0C0", "", "R0C2"]
    assert tables[0]["rows"] == [["R1C0", "", "R1C2"]]


def test_extract_tables_preserves_narrow_column_with_content():
    grid = [
        ["R0C0", "X", "R0C2"],
        ["R1C0", "", "R1C2"],
    ]
    page = make_table_page(grid, [100, 2, 100])

    tables = extract_tables(page)

    assert tables[0]["columns"] == ["R0C0", "X", "R0C2"]
    assert tables[0]["rows"] == [["R1C0", "", "R1C2"]]


# ---------- OCR (scanned PDF) ----------

@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed")
def test_scanned_pdf_uses_ocr(tmp_path):
    source = pymupdf.open()
    source.new_page().insert_text((72, 100), "DATABASE MANAGEMENT SYSTEMS NOTES", fontsize=24)
    pixmap = source[0].get_pixmap(dpi=200)

    scanned = pymupdf.open()
    page = scanned.new_page()
    page.insert_image(page.rect, pixmap=pixmap)
    path = tmp_path / "scanned.pdf"
    scanned.save(str(path))

    result = parse_pdf_fallback(path)
    assert result["pages"][0]["ocr_used"] is True
    assert "DATABASE" in " ".join(e["text"] for e in result["elements"]).upper()


def test_scanned_pdf_without_ocr_is_empty(tmp_path):
    source = pymupdf.open()
    source.new_page().insert_text((72, 100), "DATABASE MANAGEMENT SYSTEMS NOTES", fontsize=24)
    pixmap = source[0].get_pixmap(dpi=100)
    scanned = pymupdf.open()
    page = scanned.new_page()
    page.insert_image(page.rect, pixmap=pixmap)
    path = tmp_path / "scanned.pdf"
    scanned.save(str(path))

    result = parse_pdf_fallback(path, use_ocr=False)
    assert result["pages"][0]["is_empty"] is True
    assert result["pages"][0]["ocr_used"] is False


# ---------- error handling ----------

def test_missing_file():
    with pytest.raises(FileNotFoundError):
        parse_pdf_fallback("documents/notes/nonexistent.pdf")


def test_unsupported_format(tmp_path):
    file = tmp_path / "notes.txt"
    file.write_text("Test content")
    with pytest.raises(ValueError):
        parse_pdf_fallback(file)


def test_corrupted_pdf(tmp_path):
    file = tmp_path / "corrupted.pdf"
    file.write_bytes(b"this is not a real pdf file")
    with pytest.raises(PDFFallbackError):
        parse_pdf_fallback(file)


def test_empty_file(tmp_path):
    file = tmp_path / "empty.pdf"
    file.write_bytes(b"")
    with pytest.raises(PDFFallbackError):
        parse_pdf_fallback(file)


def test_encrypted_pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), TEXT_1)
    path = tmp_path / "locked.pdf"
    doc.save(
        str(path),
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="secret",
        owner_pw="owner",
    )
    doc.close()

    with pytest.raises(PDFFallbackError, match="Encrypted"):
        parse_pdf_fallback(path)


# ---------- real project document ----------

@pytest.mark.skipif(not Path(REAL_PDF).exists(), reason="project PDF not found")
def test_real_project_pdf():
    result = parse_pdf_fallback(REAL_PDF)
    pages = {p for e in result["elements"] for p in e["page_number"]}

    assert result["document_name"] == "Unit 3 IoT.pdf"
    assert len(result["elements"]) > 0
    assert len(pages) > 1
    assert min(pages) == 1