"""Normalize known parser results into metadata-bearing JSONL records."""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

from app.ingestion.metadata_extractor import (
    DEFAULT_MANIFEST_PATH,
    extract_document_metadata,
)


PageValue = Optional[Union[int, List[int]]]
NormalizedRecord = Dict[str, Any]
ValidationIssue = Dict[str, str]
REQUIRED_FIELDS = (
    "document_id",
    "course",
    "unit",
    "document",
    "page",
    "content",
    "parser_name",
    "source_path",
)
UNIT_PATTERN = re.compile(
    r"\bunit\s*(?:no\.?\s*)?([0-9]+|[ivxlcdm]+)\b", re.IGNORECASE
)


class MetadataValidationError(ValueError):
    """Raised when invalid records are passed to the JSONL writer."""

    def __init__(self, issues: Sequence[ValidationIssue]) -> None:
        self.issues = list(issues)
        messages = [issue["message"] for issue in self.issues]
        super().__init__("; ".join(messages))


def _page_value(value: Any) -> PageValue:
    """Convert parser page lists to a scalar when there is exactly one page."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        if not value:
            return None
        pages = list(value)
        if any(type(page) is not int or page < 1 for page in pages):
            raise ValueError("Page numbers must be positive integers")
        return pages[0] if len(pages) == 1 else pages
    if type(value) is not int or value < 1:
        raise ValueError("Page number must be a positive integer")
    return value


def _element_content(element: Mapping[str, Any]) -> str:
    """Read text content or retain table cells as deterministic JSON text."""
    text = element.get("text")
    if isinstance(text, str):
        return text

    if element.get("type") == "Table":
        table = {
            "columns": element.get("columns", []),
            "rows": element.get("rows", []),
        }
        return json.dumps(table, ensure_ascii=False, separators=(",", ":"))

    return ""


def _unit_from_heading(element: Mapping[str, Any], content: str) -> Optional[str]:
    """Extract a unit label only from an explicitly marked heading."""
    element_type = str(element.get("type", "")).casefold()
    if element_type not in {"heading", "section_header"}:
        return None
    match = UNIT_PATTERN.search(content)
    if match is None:
        return None
    unit_number = match.group(1)
    if unit_number.isdigit():
        unit_number = str(int(unit_number))
    else:
        unit_number = unit_number.upper()
    return "Unit {}".format(unit_number)


def _normalize_elements(
    parsed_output: Mapping[str, Any],
    source_path: Union[str, Path],
    parser_name: str,
    manifest_path: Union[str, Path],
) -> List[NormalizedRecord]:
    elements = parsed_output.get("elements")
    if not isinstance(elements, list):
        raise ValueError("Parser output must contain an elements list")

    document_metadata = extract_document_metadata(source_path, manifest_path)
    parser_document = parsed_output.get("document_name")
    if not isinstance(parser_document, str) or not parser_document.strip():
        parser_document = None

    document = document_metadata["document"] or parser_document
    if not document:
        document = Path(source_path).name or None

    parser_label = parsed_output.get("parser")
    if not isinstance(parser_label, str) or not parser_label.strip():
        parser_label = parser_name

    records: List[NormalizedRecord] = []
    current_unit: Optional[str] = None

    for index, element in enumerate(elements):
        if not isinstance(element, Mapping):
            raise ValueError("Parser element {} must be an object".format(index))

        content = _element_content(element)
        heading_unit = _unit_from_heading(element, content)
        if heading_unit is not None:
            current_unit = heading_unit

        records.append(
            {
                "document_id": document_metadata["document_id"],
                "course": document_metadata["course"],
                "unit": current_unit,
                "document": document,
                "page": _page_value(element.get("page_number")),
                "content": content,
                "parser_name": parser_label,
                "source_path": document_metadata["source_path"],
            }
        )

    return records


def normalize_docling_output(
    parsed_output: Mapping[str, Any],
    source_path: Union[str, Path],
    manifest_path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> List[NormalizedRecord]:
    """Normalize the element structure returned by docling_parser."""
    return _normalize_elements(parsed_output, source_path, "docling", manifest_path)


def normalize_pymupdf_output(
    parsed_output: Mapping[str, Any],
    source_path: Union[str, Path],
    manifest_path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> List[NormalizedRecord]:
    """Normalize the Docling-compatible structure returned by PDF fallback."""
    return _normalize_elements(parsed_output, source_path, "pymupdf", manifest_path)


def validate_metadata(record: Mapping[str, Any]) -> List[ValidationIssue]:
    """Return errors and warnings without filling unknown metadata values."""
    issues: List[ValidationIssue] = []

    def add_issue(severity: str, field: str, message: str) -> None:
        issues.append({"severity": severity, "field": field, "message": message})

    for field in REQUIRED_FIELDS:
        if field not in record:
            add_issue("error", field, "Missing required field: {}".format(field))

    for field in ("document_id", "course", "unit", "page"):
        if field in record and record[field] is None:
            add_issue("warning", field, "Metadata value is unknown: {}".format(field))

    for field in ("document", "parser_name", "source_path"):
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            add_issue("error", field, "{} must be non-empty text".format(field))

    for field in ("course", "unit", "document_id"):
        value = record.get(field)
        if value is not None and not isinstance(value, str):
            add_issue("error", field, "{} must be text or null".format(field))

    content = record.get("content")
    if not isinstance(content, str) or not content.strip():
        add_issue("error", "content", "Content must be non-empty text")

    page = record.get("page")
    if page is not None:
        pages = page if isinstance(page, list) else [page]
        if not pages or any(type(number) is not int or number < 1 for number in pages):
            add_issue(
                "error",
                "page",
                "Page must be a positive integer, a list of positive integers, or null",
            )

    return issues


def write_jsonl(
    records: Sequence[Mapping[str, Any]], output_path: Union[str, Path]
) -> List[ValidationIssue]:
    """Write valid records as UTF-8 JSON Lines and return non-fatal warnings."""
    all_issues: List[ValidationIssue] = []
    errors: List[ValidationIssue] = []
    for record_index, record in enumerate(records):
        for issue in validate_metadata(record):
            indexed_issue = dict(issue)
            indexed_issue["message"] = "Record {}: {}".format(
                record_index + 1, issue["message"]
            )
            all_issues.append(indexed_issue)
            if issue["severity"] == "error":
                errors.append(indexed_issue)

    if errors:
        raise MetadataValidationError(errors)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output_file:
        for record in records:
            output_file.write(json.dumps(record, ensure_ascii=False) + "\n")

    return [issue for issue in all_issues if issue["severity"] == "warning"]