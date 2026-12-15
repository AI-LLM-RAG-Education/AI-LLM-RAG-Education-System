"""Read document-level metadata from the project's document manifest."""

import csv
import os
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST_PATH = PROJECT_ROOT / "documents" / "document_manifest.csv"
ManifestRow = Dict[str, str]
UNIT_HEADING_PATTERN = re.compile(
    r"^\s*(unit|chapter|module)\s*(?:[-\u2013\u2014]\s*)?"
    r"(?:no\.?\s*)?([0-9]+|[ivxlcdm]+)(?=$|[\s:.,\-\u2013\u2014])",
    re.IGNORECASE,
)
HEADING_TYPES = {
    "heading",
    "sectionheader",
    "title",
    "heading1",
    "heading2",
    "heading3",
    "title1",
    "title2",
    "title3",
    "h1",
    "h2",
    "h3",
}


def _clean(value: Optional[str]) -> Optional[str]:
    """Return trimmed text, or None for a missing or blank value."""
    if value is None:
        return None
    value = value.strip()
    return value or None


def normalize_manifest_headers(
    fieldnames: Sequence[Optional[str]],
) -> Tuple[List[str], List[str], List[int]]:
    """Normalize manifest headers and report duplicate or blank columns."""
    normalized = [(name or "").strip().casefold() for name in fieldnames]
    counts = Counter(normalized)
    duplicates = sorted(
        name for name, count in counts.items() if name and count > 1
    )
    blank_positions = [
        index + 1 for index, name in enumerate(normalized) if not name
    ]
    return normalized, duplicates, blank_positions


def _normalized_element_type(value: object) -> str:
    return (
        str(value)
        .strip()
        .casefold()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )


def extract_unit_from_heading(
    element: Mapping[str, object], content: str
) -> Optional[str]:
    """Return a unit/chapter/module label only for explicitly typed headings."""
    metadata = element.get("metadata")
    heading_types = [
        element.get(key)
        for key in ("type", "element_type", "category", "label")
    ]
    if isinstance(metadata, Mapping):
        heading_types.extend(
            metadata.get(key)
            for key in ("type", "element_type", "category", "label")
        )
    is_heading = any(
        _normalized_element_type(value) in HEADING_TYPES
        for value in heading_types
        if value is not None
    )
    is_heading = is_heading or element.get("is_heading") is True
    if isinstance(metadata, Mapping):
        is_heading = is_heading or metadata.get("is_heading") is True
    if not is_heading:
        return None

    match = UNIT_HEADING_PATTERN.match(content)
    if match is None:
        return None

    heading_kind = match.group(1).capitalize()
    value = match.group(2)
    if value.isdigit():
        value = str(int(value))
    else:
        value = value.upper()
    return "{} {}".format(heading_kind, value)


def load_manifest(
    manifest_path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> List[ManifestRow]:
    """Load manifest rows after checking the columns needed for lookup."""
    path = Path(manifest_path)
    if not path.is_file():
        raise FileNotFoundError("Document manifest not found: {}".format(path))

    required_columns = {"document_id", "filename", "course", "source_path"}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as manifest_file:
            reader = csv.DictReader(manifest_file)
            if not reader.fieldnames:
                raise ValueError("Document manifest has no header")

            normalized_headers, duplicates, blank_positions = (
                normalize_manifest_headers(reader.fieldnames)
            )
            if duplicates:
                raise ValueError(
                    "Document manifest has duplicate normalized columns: {}".format(
                        ", ".join(duplicates)
                    )
                )
            if blank_positions:
                raise ValueError(
                    "Document manifest has empty column name(s) at position(s): "
                    + ", ".join(str(position) for position in blank_positions)
                )

            reader.fieldnames = normalized_headers
            missing_columns = required_columns - set(normalized_headers)
            if missing_columns:
                raise ValueError(
                    "Document manifest is missing columns: {}".format(
                        ", ".join(sorted(missing_columns))
                    )
                )

            return [
                {key: value or "" for key, value in row.items() if key}
                for row in reader
            ]
    except csv.Error as error:
        raise ValueError("Could not read document manifest: {}".format(error)) from error


def _canonical_path(value: str, project_root: Path) -> str:
    """Resolve relative manifest paths against the repository root."""
    path = Path(value)
    if not path.is_absolute():
        path = project_root / path
    return os.path.normcase(str(path.resolve()))


def extract_document_metadata(
    source_path: Union[str, Path],
    manifest_path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> Dict[str, Optional[str]]:
    """Find a document in the manifest without guessing missing metadata.

    A unique filename match is allowed when the supplied path differs from the
    manifest's relative path. Ambiguous filename matches are rejected.
    """
    manifest = Path(manifest_path)
    project_root = manifest.resolve().parent.parent
    supplied_path = str(source_path)
    supplied_name = Path(supplied_path).name
    rows = load_manifest(manifest)

    requested_key = _canonical_path(supplied_path, project_root)
    path_matches = [
        row
        for row in rows
        if _clean(row.get("source_path"))
        and _canonical_path(row["source_path"].strip(), project_root)
        == requested_key
    ]

    if len(path_matches) > 1:
        raise ValueError("Multiple manifest entries match path: {}".format(supplied_path))

    match = path_matches[0] if path_matches else None
    if match is None:
        filename_matches = [
            row
            for row in rows
            if (_clean(row.get("filename")) or "").casefold()
            == supplied_name.casefold()
        ]
        if len(filename_matches) > 1:
            raise ValueError(
                "Filename is ambiguous in the manifest: {}".format(supplied_name)
            )
        if filename_matches:
            match = filename_matches[0]

    if match is None:
        return {
            "document_id": None,
            "course": None,
            "document": supplied_name or None,
            "source_path": supplied_path or None,
        }

    course = _clean(match.get("course"))
    if course is None:
        raise ValueError(
            "Manifest entry for {} is missing required course metadata".format(
                supplied_path
            )
        )

    return {
        "document_id": _clean(match.get("document_id")),
        "course": course,
        "document": _clean(match.get("filename")) or supplied_name or None,
        "source_path": _clean(match.get("source_path")) or supplied_path or None,
    }