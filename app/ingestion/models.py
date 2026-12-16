"""Normalized data contracts for the M2 ingestion pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class NormalizedDocument:
    """A document and its extracted elements after metadata normalization."""

    document_id: str
    filename: str
    course: str
    document_type: str
    source_path: str
    file_type: str
    parser: str
    document_title: str | None = None
    elements: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""

        return asdict(self)


@dataclass
class NormalizedChunk:
    """A text chunk and the document metadata needed for retrieval."""

    chunk_id: str
    document_id: str
    filename: str
    course: str
    document_type: str
    source_path: str
    file_type: str
    parser: str
    page_number: list[int] = field(default_factory=list)
    heading: str | None = None
    element_types: list[str] = field(default_factory=list)
    text: str = ""
    source_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""

        return asdict(self)
