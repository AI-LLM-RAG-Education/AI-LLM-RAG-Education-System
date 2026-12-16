"""Orchestration for validating and parsing manifest-listed documents."""

import csv
import logging
from pathlib import Path
from typing import Any

from app.ingestion.document_validator import validate_documents
from app.ingestion.models import NormalizedDocument

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST_PATH = PROJECT_ROOT / "documents" / "document_manifest.csv"


def parse_document(path: Path) -> dict[str, Any]:
    """Load and call the existing Docling parser only when needed."""

    from app.ingestion.docling_parser import parse_document as parser

    return parser(path)


def parse_html(path: Path) -> dict[str, Any]:
    """Load and call the existing HTML parser only when needed."""

    from app.ingestion.html_parser import parse_html as parser

    return parser(path)


def parse_pdf_fallback(path: Path) -> dict[str, Any]:
    """Load and call the existing PDF fallback only when needed."""

    from app.ingestion.pdf_fallback import parse_pdf_fallback as parser

    return parser(path)


def _parse_source(path: Path) -> dict[str, Any]:
    """Dispatch a source document to its existing format parser."""

    extension = path.suffix.lower()

    if extension in {".html", ".htm"}:
        return parse_html(path)

    if extension in {".pdf", ".docx", ".pptx"}:
        if extension != ".pdf":
            result = parse_document(path)
            result.setdefault("parser", "docling")
            return result

        try:
            result = parse_document(path)
        except Exception as error:
            logger.warning(
                "Docling failed for %s; trying the PDF fallback: %s",
                path,
                error,
            )
            return parse_pdf_fallback(path)

        if not result.get("elements"):
            logger.warning(
                "Docling returned no elements for %s; "
                "trying the PDF fallback",
                path,
            )
            return parse_pdf_fallback(path)

        result.setdefault("parser", "docling")
        return result

    raise ValueError(f"No parser is configured for format: {extension}")


def run_ingestion_pipeline(
    manifest_path: str | Path | None = None,
) -> tuple[list[NormalizedDocument], list[str]]:
    """Validate a manifest and return parsed documents and reported errors.

    Validation errors stop ingestion because the validator reports them as a
    manifest-wide list rather than identifying independently processable rows.
    Parser failures are recorded per row; the remaining documents are parsed.
    """

    manifest = Path(manifest_path) if manifest_path else DEFAULT_MANIFEST_PATH
    validation_errors = validate_documents(manifest)
    if validation_errors:
        for error in validation_errors:
            logger.error("Manifest validation failed: %s", error)
        return [], validation_errors

    project_root = manifest.resolve().parent.parent
    documents: list[NormalizedDocument] = []
    errors: list[str] = []

    with manifest.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row_number, row in enumerate(reader, start=2):
            source_path = Path(row["source_path"])
            resolved_path = (
                source_path
                if source_path.is_absolute()
                else project_root / source_path
            )

            try:
                parsed = _parse_source(resolved_path)
                documents.append(
                    NormalizedDocument(
                        document_id=row["document_id"].strip(),
                        filename=row["filename"].strip(),
                        course=row["course"].strip(),
                        document_type=row["document_type"].strip(),
                        source_path=row["source_path"].strip(),
                        file_type=row["file_type"].strip(),
                        parser=parsed.get("parser", "docling"),
                        document_title=parsed.get("document_title"),
                        elements=parsed.get("elements", []),
                    )
                )
            except Exception as error:
                message = (
                    f"Row {row_number} ({row['document_id']}): "
                    f"failed to parse {row['source_path']}: {error}"
                )
                errors.append(message)
                logger.exception("%s", message)

    return documents, errors
