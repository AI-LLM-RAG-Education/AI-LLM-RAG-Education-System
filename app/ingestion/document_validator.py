
import csv
import zipfile
from collections import Counter
from pathlib import Path
from typing import List, Optional, Union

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


def validate_file(path: Path) -> Optional[str]:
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


def validate_documents(manifest_path: Union[str, Path]) -> List[str]:
    """Validate manifest metadata and all referenced documents."""

    manifest_path = Path(manifest_path)

    if not manifest_path.is_file():
        return [f"Manifest not found: {manifest_path}"]

    errors = []
    seen_ids = set()
    seen_paths = set()
    seen_filenames = set()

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

            column_counts = Counter(
                (name or "").strip().casefold() for name in reader.fieldnames
            )
            duplicate_columns = sorted(
                name for name, count in column_counts.items() if name and count > 1
            )
            if duplicate_columns:
                errors.extend(
                    "Duplicate manifest column name: {}".format(name)
                    for name in duplicate_columns
                )

            blank_columns = [
                str(index + 1)
                for index, name in enumerate(reader.fieldnames)
                if not (name or "").strip()
            ]
            if blank_columns:
                errors.append(
                    "Manifest has empty column name(s) at position(s): {}".format(
                        ", ".join(blank_columns)
                    )
                )

            missing_columns = REQUIRED_FIELDS - set(reader.fieldnames)

            if missing_columns:
                errors.append(
                    "Missing manifest columns: "
                    + ", ".join(sorted(missing_columns))
                )
                return errors

            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    errors.append(
                        f"Row {row_number}: invalid document record; "
                        "extra values have no column name"
                    )

                # Check required metadata
                for field in REQUIRED_FIELDS:
                    if not (row.get(field) or "").strip():
                        errors.append(
                            f"Row {row_number}: missing {field} "
                            f"(required column {field} is empty)"
                        )

                document_id = (row.get("document_id") or "").strip()
                filename = (row.get("filename") or "").strip()
                source_path = (row.get("source_path") or "").strip()
                file_type = (row.get("file_type") or "").strip().upper()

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
                    normalized_path = str(Path(source_path)).casefold()

                    if normalized_path in seen_paths:
                        errors.append(
                            f"Row {row_number}: duplicate document entry "
                            f"{source_path}"
                        )
                    seen_paths.add(normalized_path)

                if filename:
                    if (
                        filename in {".", ".."}
                        or Path(filename).name != filename
                        or "/" in filename
                        or "\\" in filename
                        or any(character in filename for character in '<>:"|?*')
                        or any(ord(character) < 32 for character in filename)
                    ):
                        errors.append(
                            f"Row {row_number}, column filename: invalid document "
                            f"filename {filename!r}"
                        )

                    normalized_filename = filename.casefold()
                    if normalized_filename in seen_filenames:
                        errors.append(
                            f"Row {row_number}, column filename: duplicate filename "
                            f"{filename!r} creates ambiguous manifest lookup"
                        )
                    else:
                        seen_filenames.add(normalized_filename)

                # Check extension
                if source_path:
                    path = Path(source_path)

                    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                        errors.append(
                            f"Row {row_number}: unsupported file type "
                            f"{path.suffix}"
                        )
                        continue

                    if filename and path.name.casefold() != filename.casefold():
                        errors.append(
                            f"Row {row_number}, column filename: {filename!r} does "
                            f"not match source_path filename {path.name!r}"
                        )

                    extension_type = (
                        "HTML" if path.suffix.lower() in {".html", ".htm"}
                        else path.suffix.lstrip(".").upper()
                    )
                    if file_type and file_type != extension_type:
                        errors.append(
                            f"Row {row_number}, column file_type: {file_type!r} "
                            f"does not match source_path extension {path.suffix!r}"
                        )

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
