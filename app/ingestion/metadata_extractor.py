"""Read document-level metadata from the project's document manifest."""

import csv
import os
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Union


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST_PATH = PROJECT_ROOT / "documents" / "document_manifest.csv"
ManifestRow = Dict[str, str]


def _clean(value: Optional[str]) -> Optional[str]:
    """Return trimmed text, or None for a missing or blank value."""
    if value is None:
        return None
    value = value.strip()
    return value or None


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

            missing_columns = required_columns - set(reader.fieldnames)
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
    return os.path.normcase(str(path.resolve())).casefold()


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

    return {
        "document_id": _clean(match.get("document_id")),
        "course": _clean(match.get("course")),
        "document": _clean(match.get("filename")) or supplied_name or None,
        "source_path": _clean(match.get("source_path")) or supplied_path or None,
    }