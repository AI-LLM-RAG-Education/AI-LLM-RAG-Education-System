
import csv
from pypdf import PdfWriter
from app.ingestion.document_validator import validate_documents


def create_pdf(path):
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    with open(path, "wb") as file:
        writer.write(file)


def create_manifest(tmp_path, rows):
    manifest = tmp_path / "manifest.csv"
    fields = [
        "document_id", "filename", "course",
        "document_type", "source_path", "file_type"
    ]

    with manifest.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    return manifest


def make_row(path, document_id="D001", course="Java"):
    return {
        "document_id": document_id,
        "filename": path.name,
        "course": course,
        "document_type": "Notes",
        "source_path": str(path),
        "file_type": path.suffix.lstrip(".").upper()
    }


def test_valid_pdf(tmp_path):
    pdf = tmp_path / "notes.pdf"
    create_pdf(pdf)
    manifest = create_manifest(tmp_path, [make_row(pdf)])
    assert validate_documents(manifest) == []


def test_missing_pdf(tmp_path):
    pdf = tmp_path / "missing.pdf"
    manifest = create_manifest(tmp_path, [make_row(pdf)])
    assert any("File not found" in e for e in validate_documents(manifest))


def test_empty_file(tmp_path):
    pdf = tmp_path / "empty.pdf"
    pdf.write_bytes(b"")
    manifest = create_manifest(tmp_path, [make_row(pdf)])
    assert any("Empty file" in e for e in validate_documents(manifest))


def test_unsupported_extension(tmp_path):
    file = tmp_path / "notes.xyz"
    file.write_text("test")
    manifest = create_manifest(tmp_path, [make_row(file)])
    assert any("unsupported file type" in e for e in validate_documents(manifest))


def test_missing_course_metadata(tmp_path):
    pdf = tmp_path / "notes.pdf"
    create_pdf(pdf)
    manifest = create_manifest(tmp_path, [make_row(pdf, course="")])
    assert any("missing course" in e for e in validate_documents(manifest))


def test_duplicate_document_entry(tmp_path):
    pdf = tmp_path / "notes.pdf"
    create_pdf(pdf)
    rows = [
        make_row(pdf, "D001"),
        make_row(pdf, "D002")
    ]
    manifest = create_manifest(tmp_path, rows)
    assert any("duplicate document entry" in e for e in validate_documents(manifest))
