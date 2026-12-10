import csv

import pytest

from app.ingestion.document_validator import validate_documents
from app.ingestion.metadata_extractor import extract_document_metadata


FIELDS = [
    "document_id",
    "filename",
    "course",
    "document_type",
    "source_path",
    "file_type",
]


def make_row(path, document_id="D001", filename=None, **values):
    row = {
        "document_id": document_id,
        "filename": filename or path.name,
        "course": "Java",
        "document_type": "Notes",
        "source_path": str(path),
        "file_type": "HTML",
    }
    row.update(values)
    return row


def write_manifest(path, rows, fields=FIELDS):
    with path.open("w", newline="", encoding="utf-8") as manifest:
        writer = csv.DictWriter(manifest, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def create_html(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<html><body>Notes</body></html>", encoding="utf-8")
    return path


def test_duplicate_document_ids_are_reported_with_row_and_id(tmp_path):
    first = create_html(tmp_path / "first.html")
    second = create_html(tmp_path / "second.html")
    manifest = write_manifest(
        tmp_path / "manifest.csv",
        [
            make_row(first, "D001"),
            make_row(second, "D001"),
        ],
    )

    errors = validate_documents(manifest)

    assert any("Row 3" in error and "duplicate document ID D001" in error for error in errors)


def test_empty_required_field_identifies_row_and_column(tmp_path):
    document = create_html(tmp_path / "notes.html")
    manifest = write_manifest(
        tmp_path / "manifest.csv",
        [make_row(document, course="")],
    )

    errors = validate_documents(manifest)

    assert any("Row 2" in error and "missing course" in error for error in errors)


def test_duplicate_column_names_are_rejected(tmp_path):
    document = create_html(tmp_path / "notes.html")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "document_id,filename,course,document_type,source_path,file_type,filename\n"
        f"D001,{document.name},Java,Notes,{document},HTML,duplicate\n",
        encoding="utf-8",
    )

    errors = validate_documents(manifest)

    assert any("duplicate manifest column name" in error.casefold() for error in errors)


def test_missing_manifest_file_is_reported(tmp_path):
    errors = validate_documents(tmp_path / "absent.csv")

    assert len(errors) == 1
    assert "Manifest not found" in errors[0]


def test_missing_mandatory_columns_are_reported_by_name(tmp_path):
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("document_id,filename\nD001,notes.html\n", encoding="utf-8")

    errors = validate_documents(manifest)

    assert any("Missing manifest columns" in error for error in errors)
    assert any("course" in error and "source_path" in error for error in errors)


def test_duplicate_filenames_are_reported_as_ambiguous(tmp_path):
    first = create_html(tmp_path / "one" / "notes.html")
    second = create_html(tmp_path / "two" / "notes.html")
    manifest = write_manifest(
        tmp_path / "manifest.csv",
        [
            make_row(first, "D001"),
            make_row(second, "D002"),
        ],
    )

    errors = validate_documents(manifest)

    assert any(
        "duplicate filename" in error and "ambiguous manifest lookup" in error
        for error in errors
    )


def test_filename_fallback_refuses_ambiguous_manifest_entries(tmp_path):
    first = create_html(tmp_path / "one" / "notes.html")
    second = create_html(tmp_path / "two" / "notes.html")
    manifest = write_manifest(
        tmp_path / "manifest.csv",
        [
            make_row(first, "D001"),
            make_row(second, "D002"),
        ],
    )

    with pytest.raises(ValueError, match="Filename is ambiguous"):
        extract_document_metadata(tmp_path / "elsewhere" / "notes.html", manifest)


def test_invalid_filename_and_malformed_record_are_reported(tmp_path):
    document = create_html(tmp_path / "notes.html")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        ",".join(FIELDS)
        + "\n"
        + f"D001,..\\notes.html,Java,Notes,{document},HTML,extra-value\n",
        encoding="utf-8",
    )

    errors = validate_documents(manifest)

    assert any("invalid document record" in error for error in errors)
    assert any("invalid document filename" in error for error in errors)
