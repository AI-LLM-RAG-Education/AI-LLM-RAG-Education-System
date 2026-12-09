"""Structured HTML ingestion with Unstructured, preserving content order and metadata."""

from pathlib import Path
from bs4 import BeautifulSoup
from unstructured.partition.html import partition_html as unstructured_partition_html


IGNORED_TAGS = ("script", "style", "nav", "footer", "head", "noscript", "iframe")


def load_html(file_path):
    """Read an HTML/HTM file and remove boilerplate tags before partitioning.

    Returns cleaned HTML markup (not plain text), so headings, paragraphs,
    lists and tables remain identifiable by the HTML partitioner.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")
    if path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError(f"Unsupported document format: {path.suffix}")

    # BeautifulSoup's html.parser can recover from many malformed HTML files.
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    for tag in soup.find_all(list(IGNORED_TAGS)):
        tag.decompose()

    # Return the body when present; otherwise return the parsed document.
    content = soup.body if soup.body is not None else soup
    return str(content)


def partition_html(file_path=None, text=None):
    """Partition an HTML file or HTML string into Unstructured elements.

    Exactly one of file_path or text may be supplied. Passing cleaned text
    avoids reading the file a second time in parse_html().
    """
    if (file_path is None) == (text is None):
        raise ValueError("Provide exactly one of file_path or text")

    if file_path is not None:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"Document not found: {path}")
        if path.suffix.lower() not in {".html", ".htm"}:
            raise ValueError(f"Unsupported document format: {path.suffix}")
        return unstructured_partition_html(filename=str(path))

    if not BeautifulSoup(text or "", "html.parser").get_text(" ", strip=True):
        return []
    return unstructured_partition_html(text=text)


def _table_rows(table_html):
    """Convert table HTML into a header and body rows without flattening cells."""
    soup = BeautifulSoup(table_html or "", "html.parser")
    rows = []
    for tr in soup.find_all("tr"):
        cells = [cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])]
        if cells:
            rows.append(cells)

    if not rows:
        return [], []

    # Use first row as columns when it contains TH cells; otherwise retain
    # all rows and create generic column labels.
    first_row = soup.find("tr")
    has_header = first_row is not None and first_row.find("th") is not None
    columns = rows[0] if has_header else [f"Column {i + 1}" for i in range(len(rows[0]))]
    data_rows = rows[1:] if has_header else rows
    return columns, data_rows


def extract_html_tables(elements):
    """Return structured table records from Unstructured partition elements."""
    tables = []
    for element in elements or []:
        if getattr(element, "category", "") != "Table":
            continue
        text = (getattr(element, "text", "") or "").strip()
        metadata = getattr(element, "metadata", None)
        table_html = getattr(metadata, "text_as_html", None) if metadata else None
        columns, rows = _table_rows(table_html)
        if not columns and text:
            # Fallback for tables where Unstructured does not provide HTML.
            columns, rows = ["Content"], [[text]]
        tables.append({
            "type": "Table",
            "columns": columns,
            "rows": rows,
            "text": text,
            "page_number": [],
            "docling_level": getattr(metadata, "category_depth", 0) or 0,
        })
    return tables


def extract_html_elements(elements):
    """Map Unstructured elements to ordered, Docling-compatible records."""
    result = []
    table_records = iter(extract_html_tables(elements))

    type_mapping = {
        "Title": "Heading",
        "Header": "Heading",
        "NarrativeText": "Paragraph",
        "Text": "Paragraph",
        "UncategorizedText": "Paragraph",
        "ListItem": "ListItem",
        "CodeSnippet": "Code",
        "Address": "Paragraph",
        "EmailAddress": "Paragraph",
    }

    for element in elements or []:
        category = getattr(element, "category", "")
        text = (getattr(element, "text", "") or "").strip()
        if not text:
            continue

        metadata = getattr(element, "metadata", None)
        depth = getattr(metadata, "category_depth", 0) or 0

        if category == "Table":
            table = next(table_records, None)
            if table:
                result.append(table)
            continue

        mapped_type = type_mapping.get(category)
        if mapped_type is None:
            # Keep useful textual categories as paragraphs rather than silently
            # dropping content; avoid duplicating tables and non-text items.
            if category in {"Image", "PageBreak", "FigureCaption"}:
                continue
            mapped_type = "Paragraph"

        item = {
            "type": mapped_type,
            "text": text,
            "page_number": [],
            "docling_level": depth,
        }
        result.append(item)

    return result


def parse_html(file_path):
    """Parse one HTML document into the common ingestion output structure."""
    path = Path(file_path)
    cleaned_html = load_html(path)
    partitioned_elements = partition_html(text=cleaned_html)

    return {
        "document_name": path.name,
        "parser": "unstructured",
        "elements": extract_html_elements(partitioned_elements),
    }
