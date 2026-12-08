
import csv
import zipfile
from pathlib import Path

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {
    ".pdf", ".docx", ".pptx", ".html", ".htm", ".md"
}

REQUIRED_FIELDS = {
    "document_id",
    "filename",
    "course",
    "document_type",
    "source_path",
    "file_type",
}


def validate_file(path):
    """Check whether a document is readable and structurally valid."""

    extension = path.suffix.lower()

    if not path.exists():
        return f"File not found: {path}"

    if not path.is_file():
        return f"Not a file: {path}"

    if path.stat().st_size == 0:
        return f"Empty file: {path}"

    try:
        if extension == ".pdf":
            reader = PdfReader(str(path), strict=False)

            if reader.is_encrypted:
                return f"Encrypted PDF: {path}"

            if len(reader.pages) == 0:
                return f"PDF has no readable pages: {path}"

        elif extension in {".docx", ".pptx"}:
            with zipfile.ZipFile(path, "r") as archive:
                bad_file = archive.testzip()

                if bad_file:
                    return f"Corrupted Office document: {path}"

                required_member = (
                    "word/document.xml"
                    if extension == ".docx"
                    else "ppt/presentation.xml"
                )

                if required_member not in archive.namelist():
                    return f"Invalid Office document structure: {path}"

        else:
            content = path.read_text(
                encoding="utf-8-sig",
                errors="replace"
            )

            if not content.strip():
                return f"Document contains no text: {path}"

    except Exception as error:
        return f"Unreadable or corrupted file {path}: {error}"

    return None


def validate_documents(manifest_path):
    """Validate manifest metadata and all referenced documents."""

    manifest_path = Path(manifest_path)

    if not manifest_path.is_file():
        return [f"Manifest not found: {manifest_path}"]

    errors = []
    seen_ids = set()
    seen_paths = set()

    # Manifest paths such as documents/notes/file.pdf
    # are interpreted relative to the project root.
    project_root = manifest_path.resolve().parent.parent

    try:
        with manifest_path.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:

            reader = csv.DictReader(file)

            if not reader.fieldnames:
                return ["Manifest is empty or has no header"]

            missing_columns = REQUIRED_FIELDS - set(reader.fieldnames)

            if missing_columns:
                return [
                    "Missing manifest columns: "
                    + ", ".join(sorted(missing_columns))
                ]

            for row_number, row in enumerate(reader, start=2):

                # Check required metadata
                for field in REQUIRED_FIELDS:
                    if not (row.get(field) or "").strip():
                        errors.append(
                            f"Row {row_number}: missing {field}"
                        )

                document_id = (row.get("document_id") or "").strip()
                source_path = (row.get("source_path") or "").strip()

                # Check duplicate IDs
                if document_id:
                    if document_id in seen_ids:
                        errors.append(
                            f"Row {row_number}: duplicate document ID "
                            f"{document_id}"
                        )
                    seen_ids.add(document_id)

                # Check duplicate document paths
                if source_path:
                    normalized_path = source_path.casefold()

                    if normalized_path in seen_paths:
                        errors.append(
                            f"Row {row_number}: duplicate document entry "
                            f"{source_path}"
                        )
                    seen_paths.add(normalized_path)

                # Check extension
                if source_path:
                    path = Path(source_path)

                    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                        errors.append(
                            f"Row {row_number}: unsupported file type "
                            f"{path.suffix}"
                        )
                        continue

                    # Resolve relative paths from project root
                    if not path.is_absolute():
                        path = project_root / path

                    file_error = validate_file(path)

                    if file_error:
                        errors.append(
                            f"Row {row_number}: {file_error}"
                        )

    except (OSError, csv.Error) as error:
        errors.append(f"Could not read manifest: {error}")

    return errors
