import csv

import pytest

from app.ingestion.document_validator import validate_documents
from app.ingestion.metadata_extractor import extract_document_metadata, load_manifest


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


@pytest.mark.parametrize(
    "field",
    [
        "document_id",
        "filename",
        "course",
        "document_type",
        "source_path",
        "file_type",
    ],
)
def test_each_mandatory_manifest_value_must_be_non_empty(tmp_path, field):
    document = create_html(tmp_path / "notes.html")
    row = make_row(document)
    row[field] = ""
    manifest = write_manifest(tmp_path / "manifest.csv", [row])

    errors = validate_documents(manifest)

    assert any("missing {}".format(field) in error for error in errors)


def test_duplicate_column_names_after_normalization_are_rejected(tmp_path):
    document = create_html(tmp_path / "notes.html")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "document_id,filename,course,Course,document_type,source_path,file_type\n"
        f"D001,{document.name},Java,Other,Notes,{document},HTML\n",
        encoding="utf-8",
    )

    errors = validate_documents(manifest)

    assert any(
        "duplicate manifest column name after normalization" in error.casefold()
        and "course" in error.casefold()
        for error in errors
    )
    with pytest.raises(ValueError, match="duplicate normalized columns"):
        load_manifest(manifest)


def test_manifest_headers_are_trimmed_and_case_normalized(tmp_path):
    document = create_html(tmp_path / "notes.html")
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(
            [
                " DOCUMENT_ID ",
                "Filename",
                " COURSE ",
                "Document_Type",
                "Source_Path",
                "FILE_TYPE",
            ]
        )
        writer.writerow(
            ["D001", document.name, "Java", "Notes", str(document), "HTML"]
        )

    assert validate_documents(manifest) == []
    assert extract_document_metadata(document, manifest)["course"] == "Java"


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


def test_same_filename_at_distinct_paths_is_allowed(tmp_path):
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

    assert errors == []


def test_duplicate_resolved_paths_are_reported(tmp_path):
    document = create_html(tmp_path / "notes.html")
    relative_path = document.relative_to(tmp_path.parent)
    manifest = write_manifest(
        tmp_path / "manifest.csv",
        [
            make_row(document, "D001"),
            make_row(document, "D002", source_path=str(relative_path)),
        ],
    )

    errors = validate_documents(manifest)

    assert any("duplicate document entry" in error for error in errors)


def test_missing_document_reference_is_reported(tmp_path):
    missing = tmp_path / "missing.html"
    manifest = write_manifest(
        tmp_path / "manifest.csv",
        [make_row(missing)],
    )

    errors = validate_documents(manifest)

    assert any("File not found" in error for error in errors)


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
