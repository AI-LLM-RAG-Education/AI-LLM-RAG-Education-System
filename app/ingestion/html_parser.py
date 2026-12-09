
"""HTML document parser using the Unstructured library."""

from pathlib import Path
from typing import Any

from unstructured.partition.html import partition_html


def get_category(element_type: str) -> str:
    """Identify the category of an HTML element."""

    if element_type in ["Title", "Header"]:
        return "heading"
    elif element_type == "Table":
        return "table"
    elif element_type == "ListItem":
        return "list_item"
    elif element_type == "NarrativeText":
        return "paragraph"
    elif element_type == "Text":
        return "text"
    else:
        return "other"


def parse_html(
    html_content: str,
    document_name: str = "unknown.html",
    source: str | None = None,
) -> list[dict[str, Any]]:

    """Extract structured elements from HTML content."""

    if not isinstance(html_content, str):
        raise TypeError("html_content must be a string")

    if not html_content.strip():
        return []

    elements = partition_html(text=html_content)

    results = []

    for element in elements:
        element_type = type(element).__name__

        item = {
            "element_type": element_type,
            "category": get_category(element_type),
            "text": str(element).strip(),
            "document_name": document_name,
            "source": source,
        }

        results.append(item)

    return results


def parse_html_file(file_path: str | Path) -> list[dict[str, Any]]:
    """Read and parse an HTML file."""

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"HTML file not found: {path}")

    html_content = path.read_text(encoding="utf-8", errors="replace")

    return parse_html(
        html_content,
        document_name=path.name,
        source=str(path),
    )
