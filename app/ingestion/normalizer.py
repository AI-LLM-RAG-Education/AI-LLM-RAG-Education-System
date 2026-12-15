"""Normalize parser results into metadata-bearing JSONL records."""

import json
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from app.ingestion.metadata_extractor import (
    DEFAULT_MANIFEST_PATH,
    extract_document_metadata,
    extract_unit_from_heading,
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
    if isinstance(value, str):
        stripped_value = value.strip()
        if stripped_value.isdecimal():
            value = int(stripped_value)
    if isinstance(value, (list, tuple)):
        if not value:
            return None
        pages = []
        for page in value:
            if isinstance(page, str) and page.strip().isdecimal():
                page = int(page.strip())
            if type(page) is not int or page < 1:
                raise ValueError(
                    "Page numbers must be positive integers or numeric strings"
                )
            pages.append(page)
        return pages[0] if len(pages) == 1 else pages
    if type(value) is not int or value < 1:
        raise ValueError(
            "Page number must be a positive integer or numeric string"
        )
    return value


class _HTMLTableParser(HTMLParser):
    """Extract row and cell text from HTML tables without external packages."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: List[List[str]] = []
        self.header: List[bool] = []
        self._row: Optional[List[str]] = None
        self._cell: Optional[List[str]] = None
        self._is_header_cell = False

    def handle_starttag(self, tag: str, _attrs: list) -> None:
        if tag == "tr":
            self._row = []
            self._is_header_cell = False
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []
            self._is_header_cell = self._is_header_cell or tag == "th"
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
                self.header.append(self._is_header_cell)
            self._row = None


def _object_mapping(value: Any) -> Mapping[str, Any]:
    """Convert parser element and metadata objects to mapping-like values."""
    if isinstance(value, Mapping):
        return value

    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        converted = to_dict()
        if isinstance(converted, Mapping):
            return converted

    names = (
        "type",
        "element_type",
        "category",
        "label",
        "is_heading",
        "docling_level",
        "text",
        "metadata",
        "page_number",
        "text_as_html",
        "table",
        "table_data",
        "rows",
        "columns",
        "cells",
        "file_name",
        "filename",
        "file_directory",
        "filetype",
    )
    converted = {
        name: getattr(value, name)
        for name in names
        if hasattr(value, name)
    }
    if not converted:
        raise ValueError("Parser element must be an object or mapping")
    return converted


def _metadata(element: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return optional nested parser metadata as a mapping."""
    value = element.get("metadata")
    if value is None:
        return {}
    return _object_mapping(value)


def _cell_text(cell: Any) -> str:
    """Convert common parser cell representations to text."""
    if isinstance(cell, Mapping):
        for key in ("text", "value", "content"):
            if key in cell:
                return _cell_text(cell[key])
        return json.dumps(cell, ensure_ascii=False, separators=(",", ":"))
    if cell is None:
        return ""
    if isinstance(cell, (list, tuple)):
        return " ".join(_cell_text(value) for value in cell)
    if not isinstance(cell, (str, int, float, bool)):
        for key in ("text", "value", "content"):
            value = getattr(cell, key, None)
            if value is not None:
                return _cell_text(value)
    return str(cell)


def _row_values(value: Any) -> List[List[str]]:
    """Convert structured rows/cells into a rectangular text representation."""
    if value is None:
        return []
    if isinstance(value, Mapping):
        nested = value.get("rows") or value.get("data") or value.get("cells")
        if nested is not None:
            value = nested
        else:
            value = [value]
    if not isinstance(value, (list, tuple)):
        return []

    rows: List[List[str]] = []
    for row in value:
        if isinstance(row, Mapping):
            cells = row.get("cells") or row.get("values")
            if cells is None:
                cells = list(row.values())
        else:
            cells = row if isinstance(row, (list, tuple)) else [row]
        rows.append([_cell_text(cell) for cell in cells])
    return rows


def _table_content(element: Mapping[str, Any]) -> str:
    """Return a stable JSON representation while retaining available table data."""
    metadata = _metadata(element)
    table_value = element.get("table")
    if table_value is None:
        table_value = element.get("table_data")
    if table_value is None:
        table_value = metadata.get("table_data") or metadata.get("table")
    if table_value is None:
        text_value = element.get("text")
        if isinstance(text_value, Mapping):
            table_value = text_value
        elif text_value is not None and not isinstance(text_value, (str, bytes)):
            table_value = _object_mapping(text_value)
    if isinstance(table_value, str):
        stripped_table_value = table_value.strip()
        if stripped_table_value.startswith(("{", "[")):
            try:
                decoded_table = json.loads(stripped_table_value)
            except json.JSONDecodeError:
                decoded_table = None
            if isinstance(decoded_table, (Mapping, list)):
                table_value = decoded_table

    if isinstance(table_value, Mapping):
        table = table_value
    elif isinstance(table_value, (list, tuple)):
        table = {"rows": table_value}
    elif table_value is not None and not isinstance(table_value, str):
        table = _object_mapping(table_value)
    else:
        table = {}

    columns = element.get(
        "columns", metadata.get("columns", table.get("columns", []))
    )
    if not isinstance(columns, (list, tuple)):
        columns = []
    normalized_columns = [_cell_text(column) for column in columns]

    rows_value = element.get("rows")
    if rows_value is None:
        rows_value = metadata.get(
            "rows", table.get("rows", metadata.get("cells", table.get("cells")))
        )
    rows = _row_values(rows_value)

    html_value = (
        element.get("text_as_html")
        or element.get("table_as_html")
        or element.get("html")
        or table.get("text_as_html")
        or table.get("html")
        or metadata.get("text_as_html")
    )
    if html_value is None and isinstance(table_value, str):
        html_value = table_value
    text = element.get("text")
    if not html_value and isinstance(text, str) and "<table" in text.casefold():
        html_value = text

    if not rows and isinstance(html_value, str) and html_value.strip():
        parser = _HTMLTableParser()
        parser.feed(html_value)
        if parser.rows:
            if parser.header[0]:
                normalized_columns = parser.rows[0]
                rows = parser.rows[1:]
            else:
                rows = parser.rows

    table_result: Dict[str, Any] = {
        "columns": normalized_columns,
        "rows": rows,
    }
    if not rows and not normalized_columns:
        text_value = text if isinstance(text, str) else ""
        if not text_value.strip() and isinstance(html_value, str):
            text_value = html_value
        if text_value.strip() and not (
            isinstance(html_value, str) and "<table" in html_value.casefold()
        ):
            table_result["text"] = text_value

    return json.dumps(table_result, ensure_ascii=False, separators=(",", ":"))


def _element_content(element: Mapping[str, Any]) -> str:
    """Read text content or retain table cells as deterministic JSON text."""
    element_type = str(element.get("type", "")).casefold()
    if element_type == "table":
        return _table_content(element)

    text = element.get("text")
    if isinstance(text, str):
        return text

    return ""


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

        metadata = _metadata(element)
        content = _element_content(element)
        heading_element = dict(element)
        heading_element["metadata"] = metadata
        heading_unit = extract_unit_from_heading(heading_element, content)
        if heading_unit is not None:
            current_unit = heading_unit

        page_number = element.get("page_number")
        if page_number is None:
            page_number = element.get("page", metadata.get("page_number"))
        element_type = element.get("element_type") or element.get("type")
        records.append(
            {
                "document_id": document_metadata["document_id"],
                "course": document_metadata["course"],
                "unit": current_unit,
                "document": document,
                "page": _page_value(page_number),
                "content": content,
                "element_type": str(element_type) if element_type is not None else None,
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


def normalize_unstructured_output(
    parsed_output: Union[Mapping[str, Any], Sequence[Any]],
    source_path: Union[str, Path, Sequence[Union[str, Path]]],
    manifest_path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> List[NormalizedRecord]:
    """Normalize Unstructured element dictionaries or element objects.

    Accepts either ``{"elements": [...]}`` or the element sequence returned by
    Unstructured partition functions. Batch document mappings and nested
    per-document element sequences are also accepted.
    """
    if isinstance(parsed_output, Mapping):
        raw_elements = parsed_output.get("elements")
        parser_output = dict(parsed_output)
    elif isinstance(parsed_output, Sequence) and not isinstance(
        parsed_output, (str, bytes)
    ):
        raw_elements = parsed_output
        parser_output = {}
    else:
        raise ValueError("Unstructured output must be an elements list or object")

    if not isinstance(raw_elements, (list, tuple)):
        raise ValueError("Unstructured output must contain an elements list")

    document_batch: Optional[List[Tuple[Sequence[Any], Dict[str, Any]]]] = None
    if raw_elements and all(
        isinstance(document, Mapping)
        and isinstance(document.get("elements"), (list, tuple))
        for document in raw_elements
    ):
        document_batch = [
            (document["elements"], dict(document))
            for document in raw_elements
        ]
    elif raw_elements and all(
        isinstance(document_elements, (list, tuple))
        for document_elements in raw_elements
    ):
        document_batch = [
            (
                document_elements,
                {
                    "document_name": _unstructured_batch_document_name(
                        document_elements
                    ),
                    "parser": (
                        parser_output.get("parser")
                        if parser_output
                        else None
                    ),
                },
            )
            for document_elements in raw_elements
        ]

    if document_batch is not None:
        for index, (document_elements, document) in enumerate(document_batch):
            if not document_elements:
                document_name = document.get("document_name")
                document_label = (
                    repr(document_name)
                    if isinstance(document_name, str) and document_name.strip()
                    else "at index {}".format(index)
                )
                raise ValueError(
                    "Unstructured batch document {} contains no elements".format(
                        document_label
                    )
                )

        batch_sources = _unstructured_batch_source_paths(
            source_path,
            [
                document.get("document_name")
                for _, document in document_batch
            ],
        )
        records: List[NormalizedRecord] = []
        for (document_elements, document), document_source in zip(
            document_batch, batch_sources
        ):
            document["elements"] = list(document_elements)
            records.extend(
                normalize_unstructured_output(
                    document, document_source, manifest_path
                )
            )
        return records

    if isinstance(source_path, Sequence) and not isinstance(
        source_path, (str, bytes)
    ):
        raise ValueError(
            "A source path sequence is only valid for a multi-document batch"
        )

    normalized_elements: List[Dict[str, Any]] = []
    document_name = parser_output.get("document_name")
    for index, raw_element in enumerate(raw_elements):
        try:
            element = dict(_object_mapping(raw_element))
        except (TypeError, ValueError) as error:
            raise ValueError(
                "Unstructured element {} must be an object".format(index)
            ) from error

        metadata = _metadata(element)
        original_type = (
            element.get("type")
            or element.get("category")
            or element.get("element_type")
            or type(raw_element).__name__
        )
        category = str(original_type)
        category_key = category.casefold().replace("_", "").replace(" ", "")
        type_mapping = {
            "title": "Title",
            "narrativetext": "NarrativeText",
            "text": "Text",
            "listitem": "ListItem",
            "table": "Table",
            "heading": "Heading",
            "sectionheader": "section_header",
            "paragraph": "Paragraph",
        }
        element["type"] = type_mapping.get(category_key, category)
        if "element_type" not in element:
            element["element_type"] = category

        if "page_number" not in element and metadata.get("page_number") is not None:
            element["page_number"] = metadata["page_number"]
        if "text" not in element and isinstance(element.get("element"), str):
            element["text"] = element["element"]
        if document_name is None:
            candidate = (
                metadata.get("filename")
                or metadata.get("file_name")
                or element.get("filename")
                or element.get("file_name")
            )
            if isinstance(candidate, str) and candidate.strip():
                document_name = Path(candidate).name
        normalized_elements.append(element)

    parser_output["elements"] = normalized_elements
    parser_output["document_name"] = document_name
    parser_label = parser_output.get("parser")
    if not isinstance(parser_label, str) or not parser_label.strip():
        parser_output["parser"] = "unstructured"
    return _normalize_elements(
        parser_output, source_path, "unstructured", manifest_path
    )


def _unstructured_batch_document_name(elements: Sequence[Any]) -> Optional[str]:
    """Find a document filename in a batch's first available element metadata."""
    for element in elements:
        mapping = _object_mapping(element)
        metadata = _metadata(mapping)
        candidate = (
            metadata.get("filename")
            or metadata.get("file_name")
            or mapping.get("filename")
            or mapping.get("file_name")
        )
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def _unstructured_batch_source_paths(
    source_path: Union[str, Path, Sequence[Union[str, Path]]],
    document_names: Sequence[Optional[str]],
) -> List[Path]:
    """Resolve source paths for batch documents without guessing ambiguous paths."""
    if isinstance(source_path, (str, Path)):
        base_path = Path(source_path)
        if base_path.is_dir():
            if any(not name for name in document_names):
                raise ValueError(
                    "Each batch document must provide a filename when source_path "
                    "is a directory"
                )
            return [
                Path(name) if Path(name).is_absolute() else base_path / name
                for name in document_names
                if name is not None
            ]
        if len(document_names) == 1:
            return [base_path]
        raise ValueError(
            "A multi-document batch requires a source directory or one source "
            "path per document"
        )

    if isinstance(source_path, Sequence) and not isinstance(
        source_path, (str, bytes)
    ):
        if len(source_path) != len(document_names):
            raise ValueError(
                "The source path count must match the batch document count"
            )
        if any(not isinstance(path, (str, Path)) for path in source_path):
            raise ValueError("Each batch source path must be text or a Path")
        return [Path(path) for path in source_path]

    raise ValueError(
        "Batch source_path must be a directory or one source path per document"
    )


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
    elif str(record.get("element_type") or "").casefold() == "table":
        try:
            table_content = json.loads(content)
        except json.JSONDecodeError:
            add_issue("error", "content", "Table content must be valid JSON")
        else:
            has_table_data = (
                isinstance(table_content, Mapping)
                and bool(
                    table_content.get("columns")
                    or table_content.get("rows")
                    or (
                        isinstance(table_content.get("text"), str)
                        and table_content["text"].strip()
                    )
                )
            )
            if not has_table_data:
                add_issue(
                    "error",
                    "content",
                    "Table content must contain structured data or non-empty text",
                )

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