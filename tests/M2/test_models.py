import json

from app.ingestion.models import NormalizedChunk, NormalizedDocument


def test_normalized_document_initialization_and_defaults():
    document = NormalizedDocument(
        document_id="D001",
        filename="notes.pdf",
        course="IoT",
        document_type="Notes",
        source_path="documents/notes/notes.pdf",
        file_type="PDF",
        parser="docling",
    )

    assert document.document_id == "D001"
    assert document.filename == "notes.pdf"
    assert document.course == "IoT"
    assert document.document_type == "Notes"
    assert document.source_path == "documents/notes/notes.pdf"
    assert document.file_type == "PDF"
    assert document.parser == "docling"
    assert document.document_title is None
    assert document.elements == []


def test_normalized_document_to_dict_preserves_nested_elements():
    elements = [
        {
            "type": "Table",
            "page_number": [2],
            "columns": ["Subject", "Credits"],
            "rows": [["Python", "3"], ["Java", "4"]],
            "metadata": {"source": "docling", "flags": ["verified"]},
        }
    ]
    document = NormalizedDocument(
        document_id="D002",
        filename="course.pdf",
        course="CSE",
        document_type="Syllabus",
        source_path="documents/course.pdf",
        file_type="PDF",
        parser="docling",
        document_title="Course Structure",
        elements=elements,
    )

    serialized = document.to_dict()

    assert serialized["document_title"] == "Course Structure"
    assert serialized["elements"] == elements
    assert json.loads(json.dumps(serialized)) == serialized


def test_normalized_chunk_initialization_and_defaults():
    chunk = NormalizedChunk(
        chunk_id="D001:0001",
        document_id="D001",
        filename="notes.pdf",
        course="IoT",
        document_type="Notes",
        source_path="documents/notes/notes.pdf",
        file_type="PDF",
        parser="docling",
    )

    assert chunk.chunk_id == "D001:0001"
    assert chunk.document_id == "D001"
    assert chunk.page_number == []
    assert chunk.heading is None
    assert chunk.element_types == []
    assert chunk.text == ""
    assert chunk.source_hash is None


def test_normalized_chunk_to_dict_preserves_metadata_and_lists():
    chunk = NormalizedChunk(
        chunk_id="D003:0002",
        document_id="D003",
        filename="unit.pdf",
        course="IoT",
        document_type="Notes",
        source_path="documents/notes/unit.pdf",
        file_type="PDF",
        parser="pymupdf",
        page_number=[3, 4],
        heading="Sensors",
        element_types=["Heading", "Paragraph"],
        text="Sensor content",
        source_hash="sha256:example",
    )

    serialized = chunk.to_dict()

    assert serialized == {
        "chunk_id": "D003:0002",
        "document_id": "D003",
        "filename": "unit.pdf",
        "course": "IoT",
        "document_type": "Notes",
        "source_path": "documents/notes/unit.pdf",
        "file_type": "PDF",
        "parser": "pymupdf",
        "page_number": [3, 4],
        "heading": "Sensors",
        "element_types": ["Heading", "Paragraph"],
        "text": "Sensor content",
        "source_hash": "sha256:example",
    }
    assert json.loads(json.dumps(serialized)) == serialized
