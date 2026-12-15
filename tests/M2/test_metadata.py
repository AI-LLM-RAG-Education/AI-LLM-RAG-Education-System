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
        'D001,"JAVA NOTES.pdf",Java,Notes,"{}",PDF\n'.format(tmp_path / "JAVA NOTES.pdf"),
        encoding="utf-8",
    )
    unknown_source = tmp_path / "unlisted.pdf"
    record = normalize_docling_output(
        docling_output([{"type": "Paragraph", "text": "Text", "page_number": [1]}]),
        unknown_source,
        manifest_path,
    )[0]

    assert record["course"] is None
    assert record["document_id"] is None
    assert any(
        issue["field"] == "course" and issue["severity"] == "warning"
        for issue in validate_metadata(record)
    )


def test_matching_manifest_entry_with_missing_course_is_rejected(
    manifest_path, tmp_path
):
    manifest_path.write_text(
        "document_id,filename,course,document_type,source_path,file_type\n"
        'D001,"JAVA NOTES.pdf",,Notes,"{}",PDF\n'.format(
            tmp_path / "JAVA NOTES.pdf"
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="missing required course metadata"):
        normalize_docling_output(
            docling_output([{"type": "Paragraph", "text": "Text"}]),
            tmp_path / "JAVA NOTES.pdf",
            manifest_path,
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


@pytest.mark.parametrize(
    ("page_numbers", "expected"),
    [
        ([1, 2, 3], [1, 2, 3]),
        (["1", "2", "3"], [1, 2, 3]),
        ([1, "2", 3], [1, 2, 3]),
        ([], None),
        (None, None),
    ],
)
def test_page_lists_normalize_integers_and_numeric_strings(
    manifest_path, tmp_path, page_numbers, expected
):
    record = normalize_docling_output(
        docling_output(
            [{"type": "Paragraph", "text": "Text", "page_number": page_numbers}]
        ),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

    assert record["page"] == expected


@pytest.mark.parametrize("page_numbers", [["one"], [1, "two"], [0], [""]])
def test_invalid_page_lists_raise_clear_errors(
    manifest_path, tmp_path, page_numbers
):
    with pytest.raises(ValueError, match="Page numbers must be positive integers"):
        normalize_docling_output(
            docling_output(
                [{"type": "Paragraph", "text": "Text", "page_number": page_numbers}]
            ),
            tmp_path / "JAVA NOTES.pdf",
            manifest_path,
        )


@pytest.mark.parametrize("page_number", ["one", "", "0"])
def test_invalid_scalar_page_numbers_raise_clear_errors(
    manifest_path, tmp_path, page_number
):
    with pytest.raises(ValueError, match="Page number must be a positive integer"):
        normalize_docling_output(
            docling_output(
                [{"type": "Paragraph", "text": "Text", "page_number": page_number}]
            ),
            tmp_path / "JAVA NOTES.pdf",
            manifest_path,
        )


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


def test_empty_table_is_rejected_by_metadata_validation(manifest_path, tmp_path):
    record = normalize_docling_output(
        docling_output([{"type": "Table", "text": ""}]),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

    assert json.loads(record["content"]) == {"columns": [], "rows": []}
    assert any(
        issue["field"] == "content"
        and "structured data" in issue["message"]
        and issue["severity"] == "error"
        for issue in validate_metadata(record)
    )


def test_empty_table_prevents_jsonl_write(manifest_path, tmp_path):
    record = normalize_docling_output(
        docling_output([{"type": "Table"}]),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]
    output_path = tmp_path / "empty-table.jsonl"

    with pytest.raises(MetadataValidationError, match="structured data"):
        write_jsonl([record], output_path)

    assert not output_path.exists()


def test_missing_table_structure_is_rejected(manifest_path, tmp_path):
    record = normalize_docling_output(
        docling_output([{"type": "Table"}]),
        tmp_path / "JAVA NOTES.pdf",
        manifest_path,
    )[0]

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
        ("docling", "Heading", "UNIT 1", "Unit 1"),
        ("docling", "Heading", "UNIT-I", "Unit I"),
        ("docling", "Heading", "Unit I - Introduction", "Unit I"),
        ("docling", "Heading", "Unit 2: Data Structures", "Unit 2"),
        ("docling", "section_header", "UNIT-I", "Unit I"),
        ("docling", "Section-Header", "Unit 5", "Unit 5"),
        ("pymupdf", "Heading", "Unit 2 – Networks", "Unit 2"),
        ("unstructured", "Title", "Unit IV – Architecture", "Unit IV"),
        ("docling", "Heading", "Chapter 1: Overview", "Chapter 1"),
        ("pymupdf", "Heading", "Module 3 - Design", "Module 3"),
        ("unstructured", "Title", "Module 1", "Module 1"),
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


def test_unstructured_category_and_heading_metadata_are_recognized(
    manifest_path, tmp_path
):
    class HeadingMetadata:
        label = "Heading"
        is_heading = True

    source_path = tmp_path / "JAVA NOTES.pdf"
    records = normalize_unstructured_output(
        {
            "elements": [
                {
                    "type": "Text",
                    "category": "Title",
                    "text": "Unit 1",
                },
                {
                    "type": "Text",
                    "text": "Unit 2",
                    "metadata": {"label": "Heading", "is_heading": True},
                },
                {
                    "type": "Text",
                    "text": "Chapter 1",
                    "metadata": HeadingMetadata(),
                },
                {
                    "type": "Text",
                    "element_type": "Heading",
                    "text": "Module 2",
                },
                {"type": "Paragraph", "text": "Following text"},
            ]
        },
        source_path,
        manifest_path,
    )

    assert [record["unit"] for record in records] == [
        "Unit 1",
        "Unit 2",
        "Chapter 1",
        "Module 2",
        "Module 2",
    ]


def test_unstructured_element_objects_can_expose_heading_labels(
    manifest_path, tmp_path
):
    class TitleElement:
        label = "Title"
        text = "Unit 3"

    record = normalize_unstructured_output(
        [TitleElement()], tmp_path / "JAVA NOTES.pdf", manifest_path
    )[0]

    assert record["unit"] == "Unit 3"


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


def test_unit_context_resets_between_documents(manifest_path, tmp_path):
    source_path = tmp_path / "JAVA NOTES.pdf"
    first_document = normalize_docling_output(
        docling_output([{"type": "Heading", "text": "Unit 1"}]),
        source_path,
        manifest_path,
    )
    second_document = normalize_docling_output(
        docling_output([{"type": "Paragraph", "text": "No heading here"}]),
        source_path,
        manifest_path,
    )

    assert first_document[0]["unit"] == "Unit 1"
    assert second_document[0]["unit"] is None


def test_all_parser_adapters_emit_the_same_record_schema(manifest_path, tmp_path):
    source_path = tmp_path / "JAVA NOTES.pdf"
    parsed_element = {"type": "Paragraph", "text": "Shared content", "page_number": [1]}

    records = [
        normalize_docling_output(
            {"elements": [parsed_element]}, source_path, manifest_path
        )[0],
        normalize_pymupdf_output(
            {"elements": [parsed_element]}, source_path, manifest_path
        )[0],
        normalize_unstructured_output(
            {"elements": [parsed_element]}, source_path, manifest_path
        )[0],
    ]

    expected_fields = {
        "document_id",
        "course",
        "unit",
        "document",
        "page",
        "content",
        "element_type",
        "parser_name",
        "source_path",
    }
    assert all(set(record) == expected_fields for record in records)
    assert all(record["content"] == "Shared content" for record in records)
    assert all(record["page"] == 1 for record in records)