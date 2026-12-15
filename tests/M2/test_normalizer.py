import json

import pytest

from app.ingestion.normalizer import (
    normalize_unstructured_output,
    validate_metadata,
)


@pytest.fixture
def manifest_path(tmp_path):
    source_path = tmp_path / "JAVA NOTES.pdf"
    source_path.touch()
    manifest_path = tmp_path / "document_manifest.csv"
    manifest_path.write_text(
        "document_id,filename,course,document_type,source_path,file_type\n"
        'D001,"JAVA NOTES.pdf",Java,Notes,"{}",PDF\n'.format(source_path),
        encoding="utf-8",
    )
    return manifest_path, source_path


def test_unstructured_title_preserves_heading_and_page(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        {
            "document_name": "JAVA NOTES.pdf",
            "elements": [
                {
                    "type": "Title",
                    "text": "Unit 1 – Introduction",
                    "metadata": {"page_number": 2},
                }
            ],
        },
        source,
        manifest,
    )[0]

    assert record["element_type"] == "Title"
    assert record["content"] == "Unit 1 – Introduction"
    assert record["unit"] == "Unit 1"
    assert record["page"] == 2
    assert record["document"] == "JAVA NOTES.pdf"
    assert record["source_path"] == str(source)
    assert record["parser_name"] == "unstructured"


def test_narrative_text_normalizes_as_paragraph(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [{"type": "NarrativeText", "text": "A paragraph from the page."}],
        source,
        manifest,
    )[0]

    assert record["element_type"] == "NarrativeText"
    assert record["content"] == "A paragraph from the page."
    assert record["page"] is None


def test_list_item_keeps_its_element_type(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [{"type": "ListItem", "text": "First learning outcome"}],
        source,
        manifest,
    )[0]

    assert record["element_type"] == "ListItem"
    assert record["content"] == "First learning outcome"


def test_html_table_is_normalized_to_columns_and_rows(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        {
            "elements": [
                {
                    "type": "Table",
                    "metadata": {
                        "text_as_html": (
                            "<table><tr><th>Topic</th><th>Value</th></tr>"
                            "<tr><td>Java</td><td>17</td></tr></table>"
                        ),
                        "page_number": 3,
                    },
                }
            ]
        },
        source,
        manifest,
    )[0]

    assert json.loads(record["content"]) == {
        "columns": ["Topic", "Value"],
        "rows": [["Java", "17"]],
    }
    assert record["element_type"] == "Table"
    assert record["page"] == 3


def test_empty_text_does_not_discard_structured_table_data(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [
            {
                "type": "Table",
                "text": "",
                "metadata": {
                    "table_data": {
                        "columns": ["Topic", "Value"],
                        "rows": [["Java", "17"]],
                    }
                },
            }
        ],
        source,
        manifest,
    )[0]

    assert json.loads(record["content"]) == {
        "columns": ["Topic", "Value"],
        "rows": [["Java", "17"]],
    }
    assert not [
        issue for issue in validate_metadata(record) if issue["severity"] == "error"
    ]


def test_non_empty_table_text_and_structured_data_are_valid(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [
            {
                "type": "Table",
                "text": "Topic: Java",
                "columns": ["Topic"],
                "rows": [["Java"]],
            }
        ],
        source,
        manifest,
    )[0]

    assert json.loads(record["content"]) == {
        "columns": ["Topic"],
        "rows": [["Java"]],
    }
    assert not [
        issue for issue in validate_metadata(record) if issue["severity"] == "error"
    ]


def test_parser_table_object_in_text_field_is_preserved(manifest_path):
    manifest, source = manifest_path

    class TablePayload:
        columns = ["Topic"]
        rows = [["Java"]]

    record = normalize_unstructured_output(
        [{"type": "Table", "text": TablePayload()}],
        source,
        manifest,
    )[0]

    assert json.loads(record["content"]) == {
        "columns": ["Topic"],
        "rows": [["Java"]],
    }


def test_json_encoded_table_data_is_preserved_with_empty_text(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [
            {
                "type": "Table",
                "text": "",
                "table_data": (
                    '{"columns":["Topic"],"rows":[["Java"]]}'
                ),
            }
        ],
        source,
        manifest,
    )[0]

    assert json.loads(record["content"]) == {
        "columns": ["Topic"],
        "rows": [["Java"]],
    }


def test_completely_empty_table_is_not_a_valid_record(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [{"type": "Table", "text": ""}], source, manifest
    )[0]

    assert json.loads(record["content"]) == {"columns": [], "rows": []}
    assert any(
        issue["field"] == "content"
        and issue["severity"] == "error"
        for issue in validate_metadata(record)
    )


def test_missing_parser_metadata_uses_manifest_and_null_page(manifest_path):
    manifest, source = manifest_path

    record = normalize_unstructured_output(
        [{"type": "Text", "text": "Content without optional metadata"}],
        source,
        manifest,
    )[0]

    assert record["document_id"] == "D001"
    assert record["course"] == "Java"
    assert record["document"] == "JAVA NOTES.pdf"
    assert record["page"] is None
    assert record["unit"] is None


def test_unstructured_element_objects_and_filename_metadata_are_supported(
    manifest_path,
):
    manifest, source = manifest_path

    class TitleElement:
        category = "Title"
        text = "Module 2 – Collections"
        metadata = {"filename": "JAVA NOTES.pdf", "page_number": "4"}

        def to_dict(self):
            return {
                "type": self.category,
                "text": self.text,
                "metadata": self.metadata,
            }

    record = normalize_unstructured_output(
        [TitleElement()], source, manifest
    )[0]

    assert record["document"] == "JAVA NOTES.pdf"
    assert record["page"] == 4
    assert record["unit"] == "Module 2"


def test_unstructured_document_batch_keeps_documents_and_units_separate(
    manifest_path,
):
    manifest, source = manifest_path

    records = normalize_unstructured_output(
        [
            {
                "document_name": "first.pdf",
                "parser": "unstructured",
                "elements": [
                    {"type": "Title", "text": "Unit 1"},
                    {"type": "NarrativeText", "text": "First document"},
                ],
            },
            {
                "document_name": "second.pdf",
                "parser": "unstructured",
                "elements": [
                    {"type": "NarrativeText", "text": "Second document"}
                ],
            },
        ],
        source.parent,
        manifest,
    )

    assert [record["document"] for record in records] == [
        "first.pdf",
        "first.pdf",
        "second.pdf",
    ]
    assert [record["content"] for record in records] == [
        "Unit 1",
        "First document",
        "Second document",
    ]
    assert [record["unit"] for record in records] == ["Unit 1", "Unit 1", None]
    assert [record["source_path"] for record in records] == [
        str(source.parent / "first.pdf"),
        str(source.parent / "first.pdf"),
        str(source.parent / "second.pdf"),
    ]


def test_unstructured_nested_batch_uses_element_filenames(manifest_path):
    manifest, source = manifest_path

    records = normalize_unstructured_output(
        [
            [
                {
                    "type": "Title",
                    "text": "Unit 2",
                    "metadata": {"filename": "first.pdf"},
                },
                {
                    "type": "NarrativeText",
                    "text": "First document",
                    "metadata": {"filename": "first.pdf"},
                },
            ],
            [
                {
                    "type": "NarrativeText",
                    "text": "Second document",
                    "metadata": {"filename": "second.pdf"},
                }
            ],
        ],
        source.parent,
        manifest,
    )

    assert [record["document"] for record in records] == [
        "first.pdf",
        "first.pdf",
        "second.pdf",
    ]
    assert [record["unit"] for record in records] == ["Unit 2", "Unit 2", None]
    assert [record["source_path"] for record in records] == [
        str(source.parent / "first.pdf"),
        str(source.parent / "first.pdf"),
        str(source.parent / "second.pdf"),
    ]


def test_unstructured_document_batch_reports_empty_document_identity(
    manifest_path,
):
    manifest, source = manifest_path

    with pytest.raises(
        ValueError,
        match="Unstructured batch document 'empty.pdf' contains no elements",
    ):
        normalize_unstructured_output(
            [
                {
                    "document_name": "empty.pdf",
                    "elements": [],
                }
            ],
            source.parent,
            manifest,
        )
