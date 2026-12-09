
"""
HTML ingestion and parsing module.

Responsibilities:
- Load and clean HTML files.
- Partition HTML using Unstructured.
- Extract headings, paragraphs, lists, code and tables.
- Preserve element order and useful source metadata.
"""

from pathlib import Path
from bs4 import BeautifulSoup
from unstructured.partition.html import partition_html as unstructured_partition_html


IGNORED_TAGS = [
    "script",
    "style",
    "nav",
    "footer",
    "head",
    "noscript",
    "iframe",
    "svg",
]


def load_html(file_path):
    """
    Load an HTML file and remove unwanted tags.

    Args:
        file_path: Path to the HTML file.

    Returns:
        Cleaned HTML as a string.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not an HTML file.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"HTML file not found: {file_path}")

    if not path.is_file():
        raise ValueError(f"Expected a file, received: {file_path}")

    if path.suffix.lower() not in (".html", ".htm"):
        raise ValueError("Only .html and .htm files are supported.")

    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")

    for tag_name in IGNORED_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    return str(soup)


def partition_html(file_path=None, text=None):
    """
    Partition an HTML file or HTML string into Unstructured elements.

    Provide either file_path or text, but not both.

    Args:
        file_path: Optional path to an HTML file.
        text: Optional HTML markup string.

    Returns:
        A list of Unstructured elements.
    """
    if file_path is not None and text is not None:
        raise ValueError("Provide either file_path or text, not both.")

    if file_path is None and text is None:
        raise ValueError("An HTML file path or HTML text is required.")

    if file_path is not None:
        html = load_html(file_path)
    else:
        soup = BeautifulSoup(text, "html.parser")

        for tag_name in IGNORED_TAGS:
            for tag in soup.find_all(tag_name):
                tag.decompose()

        html = str(soup)

    if not html.strip():
        return []

    return unstructured_partition_html(text=html)


def _get_metadata(element):
    """Convert Unstructured element metadata into a dictionary."""
    metadata = getattr(element, "metadata", None)

    if metadata is None:
        return {}

    try:
        return metadata.to_dict()
    except (AttributeError, TypeError):
        return {}


def _get_table_rows(table_html):
    """
    Convert HTML table markup into columns and row dictionaries.

    Returns:
        A tuple: (columns, rows)
    """
    soup = BeautifulSoup(table_html, "html.parser")
    table = soup.find("table")

    if table is None:
        return [], []

    rows = table.find_all("tr")
    if not rows:
        return [], []

    header_cells = rows[0].find_all(["th", "td"], recursive=False)
    columns = [
        cell.get_text(" ", strip=True)
        for cell in header_cells
    ]

    # If the table has no header row, create generic column names.
    if not any(columns):
        first_row = rows[0].find_all(["th", "td"], recursive=False)
        columns = [
            f"column_{index + 1}"
            for index in range(len(first_row))
        ]
        data_rows = rows
    else:
        data_rows = rows[1:]

    result = []

    for row in data_rows:
        cells = row.find_all(["th", "td"], recursive=False)
        values = [cell.get_text(" ", strip=True) for cell in cells]

        if not values:
            continue

        row_data = {}

        for index, value in enumerate(values):
            if index < len(columns):
                column_name = columns[index] or f"column_{index + 1}"
            else:
                column_name = f"column_{index + 1}"

            row_data[column_name] = value

        result.append(row_data)

    return columns, result


def extract_html_tables(elements):
    """
    Extract structured table data from Unstructured elements.

    Args:
        elements: Elements returned by partition_html().

    Returns:
        A list of dictionaries containing table columns and rows.
    """
    tables = []

    for element in elements:
        category = getattr(element, "category", "")

        if category != "Table":
            continue

        metadata = _get_metadata(element)
        table_html = metadata.get("text_as_html")

        if table_html:
            columns, rows = _get_table_rows(table_html)
        else:
            columns, rows = [], []

        tables.append({
            "type": "Table",
            "text": str(element).strip(),
            "columns": columns,
            "rows": rows,
            "metadata": metadata,
        })

    return tables


def extract_html_elements(elements):
    """
    Convert Unstructured elements into the project's common element format.

    The original order of the elements is preserved.
    """
    extracted = []

    category_mapping = {
        "Title": "Heading",
        "Header": "Heading",
        "Heading": "Heading",
        "NarrativeText": "Paragraph",
        "Text": "Paragraph",
        "UncategorizedText": "Paragraph",
        "ListItem": "ListItem",
        "CodeSnippet": "Code",
        "Formula": "Paragraph",
    }

    for element in elements:
        category = getattr(element, "category", "")
        text = str(element).strip()
        metadata = _get_metadata(element)

        if not text and category != "Table":
            continue

        if category == "Table":
            table_html = metadata.get("text_as_html", "")

            if table_html:
                columns, rows = _get_table_rows(table_html)
            else:
                columns, rows = [], []

            extracted.append({
                "type": "Table",
                "text": text,
                "columns": columns,
                "rows": rows,
                "metadata": metadata,
            })
            continue

        element_type = category_mapping.get(category)

        # Ignore categories that are not relevant to text ingestion.
        if element_type is None:
            continue

        record = {
            "type": element_type,
            "text": text,
            "metadata": metadata,
        }

        # Preserve heading depth when Unstructured provides it.
        if element_type == "Heading":
            depth = metadata.get("category_depth")
            if depth is not None:
                record["docling_level"] = depth

        # Preserve page number when available.
        page_number = metadata.get("page_number")
        if page_number is not None:
            record["page_number"] = page_number

        extracted.append(record)

    return extracted


def parse_html(file_path):
    """
    Complete HTML parsing pipeline.

    Returns:
        {
            "document_name": "...",
            "parser": "unstructured",
            "elements": [...]
        }
    """
    path = Path(file_path)

    html = load_html(path)
    elements = partition_html(text=html)
    extracted_elements = extract_html_elements(elements)

    return {
        "document_name": path.name,
        "parser": "unstructured",
        "elements": extracted_elements,
    }
