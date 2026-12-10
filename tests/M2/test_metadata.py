import json

import pytest

from app.ingestion.normalizer import (
    MetadataValidationError,
    normalize_docling_output,
    normalize_pymupdf_output,
    normalize_unstructured_output,
    validate_metadata,
    write_jsonl,
)


@pytest.fixture
def manifest_path(tmp_path):
    document = tmp_path / "JAVA NOTES.pdf"
    document.touch()
    manifest = tmp_path / "document_manifest.csv"
    manifest.write_text(
        "document_id,filename,course,document_type,source_path,file_type\n"
        'D001,"JAVA NOTES.pdf",Java,Notes,"{}",PDF\n'.format(document),
        encoding="utf-8",
    )
    return manifest


def docling_output(elements=None, document_name="JAVA NOTES.pdf"):
    if elements is None:
        elements = [
            {"type": "Heading", "text": "Unit 1: Introduction", "page_number": [1]},
            {"type": "Paragraph", "text": "Java content", "page_number": [4]},
        ]
    return {"document_name": document_name, "elements": elements}


def test_valid_metadata_and_docling_normalization(manifest_path, tmp_path):
    source_path = tmp_path / "JAVA NOTES.pdf"
    records = normalize_docling_output(
        docling_output(), source_path, manifest_path
    )

    assert records == [
        {
            "document_id": "D001",
            "course": "Java",
            "unit": "Unit 1",
            "document": "JAVA NOTES.pdf",
            "page": 1,
            "content": "Unit 1: Introduction",
            "element_type": "Heading",
            "parser_name": "docling",
            "source_path": str(source_path),
        },
        {
            "document_id": "D001",
            "course": "Java",
            "unit": "Unit 1",
            "document": "JAVA NOTES.pdf",
            "page": 4,
            "content": "Java content",
            "element_type": "Paragraph",
            "parser_name": "docling",
            "source_path": str(source_path),
        },
    ]
    assert validate_metadata(records[1]) == []


def test_missing_course_is_preserved_and_warned(manifest_path, tmp_path):
    manifest_path.write_text(
        "document_id,filename,course,document_type,source_path,file_type\n"
        'D001,"JAVA NOTES.pdf",,Notes,"{}",PDF\n'.format(
            tmp_path / "JAVA NOTES.pdf"
        ),
        encoding="utf-8",
    )
    record = normalize_docling_output(
        docling_output([{"type": "Paragraph", "text": "Text", "page_number": [1]}]),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

    assert record["course"] is None
    assert any(
        issue["field"] == "course" and issue["severity"] == "warning"
        for issue in validate_metadata(record)
    )


def test_missing_unit_is_preserved_and_warned(manifest_path, tmp_path):
    record = normalize_docling_output(
        docling_output([{"type": "Paragraph", "text": "Text", "page_number": [1]}]),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

    assert record["unit"] is None
    assert any(
        issue["field"] == "unit" and issue["severity"] == "warning"
        for issue in validate_metadata(record)
    )


def test_invalid_page_number_is_an_error():
    record = {
        "document_id": "D001",
        "course": "Java",
        "unit": None,
        "document": "JAVA NOTES.pdf",
        "page": 0,
        "content": "Text",
        "parser_name": "docling",
        "source_path": "documents/notes/JAVA NOTES.pdf",
    }

    assert any(
        issue["field"] == "page" and issue["severity"] == "error"
        for issue in validate_metadata(record)
    )


def test_pymupdf_normalization_preserves_parser_and_page_list(
    manifest_path, tmp_path
):
    parsed_output = {
        "document_name": "JAVA NOTES.pdf",
        "parser": "pymupdf",
        "elements": [
            {"type": "Paragraph", "text": "Text on two pages", "page_number": [2, 3]}
        ],
    }

    record = normalize_pymupdf_output(
        parsed_output, tmp_path / "JAVA NOTES.pdf", manifest_path
    )[0]

    assert record["parser_name"] == "pymupdf"
    assert record["page"] == [2, 3]


def test_table_content_is_preserved_as_json_text(manifest_path, tmp_path):
    record = normalize_docling_output(
        docling_output(
            [{"type": "Table", "columns": ["Topic"], "rows": [["Java"]], "page_number": [2]}]
        ),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

    assert json.loads(record["content"]) == {
        "columns": ["Topic"],
        "rows": [["Java"]],
    }


def test_empty_content_is_an_error():
    record = {
        "document_id": "D001",
        "course": "Java",
        "unit": None,
        "document": "JAVA NOTES.pdf",
        "page": 1,
        "content": " ",
        "parser_name": "docling",
        "source_path": "documents/notes/JAVA NOTES.pdf",
    }

    assert any(
        issue["field"] == "content" and issue["severity"] == "error"
        for issue in validate_metadata(record)
    )


def test_missing_document_name_is_an_error():
    record = {
        "document_id": "D001",
        "course": "Java",
        "unit": None,
        "document": None,
        "page": 1,
        "content": "Text",
        "parser_name": "docling",
        "source_path": "documents/notes/JAVA NOTES.pdf",
    }

    assert any(
        issue["field"] == "document" and issue["severity"] == "error"
        for issue in validate_metadata(record)
    )


def test_jsonl_output_contains_one_json_object_per_record(manifest_path, tmp_path):
    records = normalize_docling_output(
        docling_output(), tmp_path / "JAVA NOTES.pdf", manifest_path
    )
    output_path = tmp_path / "output" / "parsed_chunks.jsonl"

    warnings = write_jsonl(records, output_path)

    lines = output_path.read_text(encoding="utf-8").splitlines()
    assert warnings == []
    assert len(lines) == len(records)
    assert json.loads(lines[0]) == records[0]


def test_jsonl_rejects_invalid_records_without_writing(tmp_path):
    output_path = tmp_path / "invalid.jsonl"
    invalid_record = {"content": ""}

    with pytest.raises(MetadataValidationError):
        write_jsonl([invalid_record], output_path)

    assert not output_path.exists()


@pytest.mark.parametrize(
    ("parser_name", "element_type", "heading", "expected_unit"),
    [
        ("docling", "Heading", "Unit 1: Introduction", "Unit 1"),
        ("docling", "section_header", "UNIT-I", "Unit I"),
        ("docling", "Section-Header", "Unit 5", "Unit 5"),
        ("pymupdf", "Heading", "Unit 2 – Networks", "Unit 2"),
        ("unstructured", "Title", "Unit IV – Architecture", "Unit IV"),
        ("docling", "Heading", "Chapter 1: Overview", "Chapter 1"),
        ("pymupdf", "Heading", "Module 3 - Design", "Module 3"),
    ],
)
def test_typed_heading_updates_unit_context(
    manifest_path, tmp_path, parser_name, element_type, heading, expected_unit
):
    source_path = tmp_path / "JAVA NOTES.pdf"
    normalize = {
        "docling": normalize_docling_output,
        "pymupdf": normalize_pymupdf_output,
        "unstructured": normalize_unstructured_output,
    }[parser_name]
    parser_elements = [
        {"type": element_type, "text": heading, "page_number": [1]},
        {"type": "Paragraph", "text": "Following text", "page_number": [1]},
    ]
    parsed_output = {"elements": parser_elements}

    records = normalize(parsed_output, source_path, manifest_path)

    assert records[0]["unit"] == expected_unit
    assert records[1]["unit"] == expected_unit


def test_ordinary_paragraph_with_unit_words_does_not_set_context(
    manifest_path, tmp_path
):
    record = normalize_docling_output(
        docling_output(
            [{"type": "Paragraph", "text": "The unit 1 topic follows.", "page_number": [1]}]
        ),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

    assert record["unit"] is None


def test_heading_context_changes_only_after_an_explicit_heading(
    manifest_path, tmp_path
):
    records = normalize_docling_output(
        docling_output(
            [
                {"type": "Heading", "text": "Unit 1", "page_number": [1]},
                {"type": "Paragraph", "text": "Unit 4 is mentioned here", "page_number": [1]},
                {"type": "section_header", "text": "Unit 2", "page_number": [2]},
                {"type": "Paragraph", "text": "Second unit content", "page_number": [2]},
            ]
        ),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )

    assert [record["unit"] for record in records] == [
        "Unit 1",
        "Unit 1",
        "Unit 2",
        "Unit 2",
    ]