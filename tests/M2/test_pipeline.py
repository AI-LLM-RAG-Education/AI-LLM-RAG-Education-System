import csv
from pathlib import Path
from unittest.mock import Mock

from app.ingestion import pipeline
from app.ingestion.models import NormalizedDocument


MANIFEST_FIELDS = [
    "document_id",
    "filename",
    "course",
    "document_type",
    "source_path",
    "file_type",
]


def write_manifest(tmp_path, rows):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir(exist_ok=True)
    manifest = documents_dir / "document_manifest.csv"

    with manifest.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    return manifest


def make_row(source_path, document_id="D001"):
    source = Path(source_path)
    return {
        "document_id": document_id,
        "filename": source.name,
        "course": "IoT",
        "document_type": "Notes",
        "source_path": str(source_path),
        "file_type": source.suffix.lstrip(".").upper(),
    }


def test_pipeline_validates_manifest_and_normalizes_parser_result(
    tmp_path, monkeypatch
):
    relative_path = Path("documents/notes/notes.html")
    source = tmp_path / relative_path
    source.parent.mkdir(parents=True)
    source.write_text("<html><body>Notes</body></html>", encoding="utf-8")
    manifest = write_manifest(tmp_path, [make_row(relative_path)])

    elements = [
        {
            "type": "Paragraph",
            "text": "Course notes",
            "page_number": [],
            "docling_level": 0,
        }
    ]
    parse_html = Mock(
        return_value={
            "document_name": "notes.html",
            "document_title": "IoT Notes",
            "parser": "unstructured",
            "elements": elements,
        }
    )
    monkeypatch.setattr(pipeline, "parse_html", parse_html)

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    assert errors == []
    assert len(documents) == 1
    assert isinstance(documents[0], NormalizedDocument)
    assert documents[0].document_id == "D001"
    assert documents[0].filename == "notes.html"
    assert documents[0].course == "IoT"
    assert documents[0].document_type == "Notes"
    assert documents[0].source_path == str(relative_path)
    assert documents[0].file_type == "HTML"
    assert documents[0].parser == "unstructured"
    assert documents[0].document_title == "IoT Notes"
    assert documents[0].elements == elements
    parse_html.assert_called_once_with(source)


def test_pipeline_routes_html_pdf_docx_and_pptx(tmp_path, monkeypatch):
    extensions = [".html", ".htm", ".pdf", ".docx", ".pptx"]
    relative_paths = [
        Path(f"documents/notes/sample{extension}")
        for extension in extensions
    ]
    manifest = write_manifest(
        tmp_path,
        [
            make_row(source_path, f"D{index:03}")
            for index, source_path in enumerate(relative_paths, start=1)
        ],
    )
    monkeypatch.setattr(pipeline, "validate_documents", Mock(return_value=[]))
    parse_html = Mock(
        side_effect=[
            {"parser": "unstructured", "elements": []},
            {"parser": "unstructured", "elements": []},
        ]
    )
    parse_document = Mock(
        side_effect=[
            {"elements": [{"type": "Paragraph", "text": extension}]}
            for extension in extensions[2:]
        ]
    )
    monkeypatch.setattr(pipeline, "parse_html", parse_html)
    monkeypatch.setattr(pipeline, "parse_document", parse_document)

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    expected_paths = [
        tmp_path / relative_path for relative_path in relative_paths
    ]
    assert errors == []
    assert len(documents) == len(extensions)
    assert [call.args[0] for call in parse_html.call_args_list] == (
        expected_paths[:2]
    )
    assert [call.args[0] for call in parse_document.call_args_list] == (
        expected_paths[2:]
    )
    assert [document.parser for document in documents] == [
        "unstructured",
        "unstructured",
        "docling",
        "docling",
        "docling",
    ]


def test_pipeline_uses_pdf_fallback_when_docling_raises(
    tmp_path, monkeypatch
):
    relative_path = Path("documents/notes/fallback.pdf")
    manifest = write_manifest(tmp_path, [make_row(relative_path)])
    monkeypatch.setattr(pipeline, "validate_documents", Mock(return_value=[]))
    monkeypatch.setattr(
        pipeline,
        "parse_document",
        Mock(side_effect=RuntimeError("Docling conversion failed")),
    )
    fallback_elements = [
        {
            "type": "Paragraph",
            "text": "Recovered text",
            "page_number": [1],
            "docling_level": 0,
        }
    ]
    parse_pdf_fallback = Mock(
        return_value={
            "parser": "pymupdf",
            "elements": fallback_elements,
            "pages": [{"page_number": 1, "is_empty": False}],
        }
    )
    monkeypatch.setattr(pipeline, "parse_pdf_fallback", parse_pdf_fallback)

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    expected_path = tmp_path / relative_path
    assert errors == []
    assert documents[0].parser == "pymupdf"
    assert documents[0].elements == fallback_elements
    parse_pdf_fallback.assert_called_once_with(expected_path)


def test_pipeline_uses_pdf_fallback_when_docling_returns_no_elements(
    tmp_path, monkeypatch
):
    relative_path = Path("documents/notes/empty.pdf")
    manifest = write_manifest(tmp_path, [make_row(relative_path)])
    monkeypatch.setattr(pipeline, "validate_documents", Mock(return_value=[]))
    monkeypatch.setattr(
        pipeline, "parse_document", Mock(return_value={"elements": []})
    )
    fallback = {"parser": "pymupdf", "elements": [{"type": "Paragraph"}]}
    parse_pdf_fallback = Mock(return_value=fallback)
    monkeypatch.setattr(pipeline, "parse_pdf_fallback", parse_pdf_fallback)

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    assert errors == []
    assert documents[0].parser == "pymupdf"
    assert documents[0].elements == fallback["elements"]
    parse_pdf_fallback.assert_called_once_with(tmp_path / relative_path)


def test_pipeline_continues_after_individual_parser_failure(
    tmp_path, monkeypatch
):
    first_path = Path("documents/html/fails.html")
    second_path = Path("documents/html/succeeds.html")
    manifest = write_manifest(
        tmp_path,
        [make_row(first_path, "D001"), make_row(second_path, "D002")],
    )
    monkeypatch.setattr(pipeline, "validate_documents", Mock(return_value=[]))
    monkeypatch.setattr(
        pipeline,
        "parse_html",
        Mock(
            side_effect=[
                RuntimeError("unreadable document"),
                {"parser": "unstructured", "elements": [{"text": "ok"}]},
            ]
        ),
    )

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    assert [document.document_id for document in documents] == ["D002"]
    assert len(errors) == 1
    assert "D001" in errors[0]
    assert "unreadable document" in errors[0]


def test_pipeline_returns_validation_errors_without_parsing(
    tmp_path, monkeypatch
):
    manifest = write_manifest(
        tmp_path, [make_row("documents/notes/not-parsed.pdf")]
    )
    validation_errors = ["Row 2: invalid source document"]
    monkeypatch.setattr(
        pipeline,
        "validate_documents",
        Mock(return_value=validation_errors),
    )
    parse_document = Mock()
    parse_html = Mock()
    parse_pdf_fallback = Mock()
    monkeypatch.setattr(pipeline, "parse_document", parse_document)
    monkeypatch.setattr(pipeline, "parse_html", parse_html)
    monkeypatch.setattr(pipeline, "parse_pdf_fallback", parse_pdf_fallback)

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    assert documents == []
    assert errors == validation_errors
    parse_document.assert_not_called()
    parse_html.assert_not_called()
    parse_pdf_fallback.assert_not_called()


def test_pipeline_preserves_absolute_source_path(tmp_path, monkeypatch):
    source = tmp_path / "external" / "notes.html"
    manifest = write_manifest(tmp_path, [make_row(source)])
    monkeypatch.setattr(pipeline, "validate_documents", Mock(return_value=[]))
    parse_html = Mock(return_value={"elements": []})
    monkeypatch.setattr(pipeline, "parse_html", parse_html)

    documents, errors = pipeline.run_ingestion_pipeline(manifest)

    assert errors == []
    parse_html.assert_called_once_with(source)
    assert documents[0].source_path == str(source)
