
from pathlib import Path
from bs4 import BeautifulSoup
from unstructured.partition.html import partition_html


def load_html(file_path):
    """Load HTML and remove unnecessary webpage content."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")

    if path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Unsupported document format")

    soup = BeautifulSoup(path.read_bytes(), "html.parser")

    for tag in soup.find_all([
        "script", "style", "nav", "footer",
        "head", "noscript", "iframe"
    ]):
        tag.decompose()

    content = soup.body or soup

    return str(content)


def extract_table(html, text):
    """Extract table columns and rows."""

    soup = BeautifulSoup(html or "", "html.parser")
    rows = []

    for row in soup.find_all("tr"):
        cells = [
            cell.get_text(" ", strip=True)
            for cell in row.find_all(["th", "td"])
        ]

        if cells:
            rows.append(cells)

    if not rows:
        return ["Content"], [[text]] if text else []

    return rows[0], rows[1:]


def extract_html_elements(html):
    """Extract structured elements using Unstructured."""

    soup = BeautifulSoup(html, "html.parser")

    if not soup.get_text(strip=True):
        return []

    elements = partition_html(text=html)
    result = []

    type_mapping = {
        "Title": "Heading",
        "NarrativeText": "Paragraph",
        "Text": "Paragraph",
        "UncategorizedText": "Paragraph",
        "ListItem": "ListItem",
        "CodeSnippet": "Code"
    }

    for element in elements:
        category = element.category
        text = element.text.strip()

        if not text:
            continue

        item = {
            "page_number": [],
            "docling_level": (
                element.metadata.category_depth or 0
            )
        }

        if category == "Table":
            columns, rows = extract_table(
                element.metadata.text_as_html, text
            )

            item.update({
                "type": "Table",
                "columns": columns,
                "rows": rows
            })

        elif category in type_mapping:
            item.update({
                "type": type_mapping[category],
                "text": text
            })

        else:
            continue

        result.append(item)

    return result


def parse_html(file_path):
    """Return Docling-compatible HTML parsing output."""

    html = load_html(file_path)

    return {
        "document_name": Path(file_path).name,
        "parser": "unstructured",
        "elements": extract_html_elements(html)
    }
