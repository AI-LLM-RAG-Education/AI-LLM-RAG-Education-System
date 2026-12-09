
from pathlib import Path
import pytest

from app.ingestion.docling_parser import parse_document


PDF = "documents/notes/Unit 3 IoT.pdf"
DOCX = "documents/syllabus/Human Resources & Project Management Syllabus.docx"
PPTX = "documents/presentations/DSA_Presentation.pptx"
HTML = "documents/html/FastAPI - FastAPI.html"


@pytest.fixture(scope="module")
def pdf_result():
    return parse_document(PDF)


def test_pdf_conversion(pdf_result):
    assert pdf_result["document_name"] == "Unit 3 IoT.pdf"
    assert len(pdf_result["elements"]) > 0


def test_pdf_page_information(pdf_result):
    for element in pdf_result["elements"]:
        assert "page_number" in element


def test_pdf_table_extraction(pdf_result):
    tables = [
        e for e in pdf_result["elements"]
        if e["type"] == "Table"
    ]
    assert len(tables) > 0

    for table in tables:
        assert "columns" in table
        assert "rows" in table


def test_docx_conversion():
    result = parse_document(DOCX)
    assert len(result["elements"]) > 0


def test_pptx_conversion():
    result = parse_document(PPTX)
    assert len(result["elements"]) > 0


def test_html_conversion():
    result = parse_document(HTML)
    assert len(result["elements"]) > 0


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        parse_document("documents/notes/nonexistent.pdf")


def test_unsupported_format(tmp_path):
    file = tmp_path / "unsupported.txt"
    file.write_text("Test content")

    with pytest.raises(ValueError):
        parse_document(str(file))
def test_pdf_multiple_pages(pdf_result):
    pages = {
        page
        for element in pdf_result["elements"]
        for page in element["page_number"]
    }

    assert len(pages) > 1