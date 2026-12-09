
"""Structured HTML ingestion using Unstructured."""

from pathlib import Path
from bs4 import BeautifulSoup
from unstructured.partition.html import partition_html as unstructured_partition_html


IGNORED_TAGS = (
    "script", "style", "nav", "footer",
    "head", "noscript", "iframe"
)


def load_html(file_path):
    """Load HTML and remove unnecessary webpage content."""
    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")

    if path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Unsupported document format")

    soup = BeautifulSoup(path.read_bytes(), "html.parser")

    for tag in soup.find_all(list(IGNORED_TAGS)):
        tag.decompose()

    content = soup.body if soup.body is not None else soup
    return str(content)


def partition_html(file_path=None, text=None):
    """Partition an HTML file or HTML string."""

    if (file_path is None) == (text is None):
        raise ValueError("Provide exactly one of file_path or text")

    if file_path is not None:
        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError(f"Document not found: {path}")

        if path.suffix.lower() not in {".html", ".htm"}:
            raise ValueError("Unsupported document format")

        return unstructured_partition_html(filename=str(path))

    if not BeautifulSoup(text or "", "html.parser").get_text(
        " ", strip=True
    ):
        return []

    return unstructured_partition_html(text=text)


def extract_table(html, text):
    """Extract tables with headers, empty cells and merged cells."""

    soup = BeautifulSoup(html or "", "html.parser")
    table = soup.find("table") or soup

    grid = {}
    header_rows = []

    for row_index, row in enumerate(table.find_all("tr")):
        column_index = 0

        cells = row.find_all(
            ["th", "td"], recursive=False
        )

        if cells and all(cell.name == "th" for cell in cells):
            header_rows.append(row_index)

        for cell in cells:
            value = cell.get_text(" ", strip=True)

            try:
                rowspan = max(1, int(cell.get("rowspan", 1)))
                colspan = max(1, int(cell.get("colspan", 1)))

            except (ValueError, TypeError):
                rowspan, colspan = 1, 1

            while any(
                (row_index, column_index + c) in grid
                for c in range(colspan)
            ):
                column_index += 1

            for r in range(rowspan):
                for c in range(colspan):
                    grid[
                        row_index + r,
                        column_index + c
                    ] = value

            column_index += colspan

    if not grid:
        return ["Content"], [[text]] if text else []

    width = max(c for r, c in grid) + 1
    height = max(r for r, c in grid) + 1

    rows = [
        [grid.get((r, c), "") for c in range(width)]
        for r in range(height)
    ]

    if 0 in header_rows:
        columns = rows[0]
        rows = rows[1:]

    else:
        columns = [
            f"Column_{i + 1}" for i in range(width)
        ]

    return columns, rows


def prepare_html(html):
    """Expand merged table cells before partitioning."""

    soup = BeautifulSoup(html, "html.parser")
    changed = False

    for table in soup.find_all("table"):
        if not (
            table.find(attrs={"rowspan": True})
            or table.find(attrs={"colspan": True})
        ):
            continue

        first_row = table.find("tr")

        first_cells = (
            first_row.find_all(["th", "td"], recursive=False)
            if first_row else []
        )

        has_header = bool(first_cells) and all(
            cell.name == "th" for cell in first_cells
        )

        columns, rows = extract_table(
            str(table), table.get_text(" ", strip=True)
        )

        new_table = soup.new_tag("table")

        if has_header:
            tr = soup.new_tag("tr")

            for value in columns:
                cell = soup.new_tag("th")
                cell.string = value
                tr.append(cell)

            new_table.append(tr)

        for row in rows:
            tr = soup.new_tag("tr")

            for value in row:
                cell = soup.new_tag("td")
                cell.string = value
                tr.append(cell)

            new_table.append(tr)

        table.replace_with(new_table)
        changed = True

    return str(soup) if changed else html


def extract_html_tables(elements):
    """Return structured table records."""

    tables = []

    for element in elements or []:
        if getattr(element, "category", "") != "Table":
            continue

        text = (getattr(element, "text", "") or "").strip()
        metadata = getattr(element, "metadata", None)

        table_html = getattr(
            metadata, "text_as_html", None
        )

        columns, rows = extract_table(table_html, text)

        tables.append({
            "type": "Table",
            "columns": columns,
            "rows": rows,
            "text": text,
            "page_number": [],
            "docling_level": (
                getattr(metadata, "category_depth", 0) or 0
            )
        })

    return tables


def extract_html_elements(elements):
    """Convert HTML or partitioned elements into common JSON."""

    if isinstance(elements, str):
        try:
            elements = partition_html(
                text=prepare_html(elements)
            )

        except Exception as error:
            raise RuntimeError(
                f"Unstructured HTML parsing failed: {error}"
            ) from error

    result = []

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
        metadata = getattr(element, "metadata", None)

        if category == "Table":
            result.extend(extract_html_tables([element]))
            continue

        if not text:
            continue

        if category in {"Image", "PageBreak", "FigureCaption"}:
            continue

        result.append({
            "type": type_mapping.get(category, "Paragraph"),
            "text": text,
            "page_number": [],
            "docling_level": (
                getattr(metadata, "category_depth", 0) or 0
            )
        })

    return result


def parse_html(file_path):
    """Return Docling-compatible HTML parsing output."""

    path = Path(file_path)
    html = load_html(path)

    soup = BeautifulSoup(
        path.read_bytes(), "html.parser"
    )

    title = (
        soup.title.get_text(strip=True)
        if soup.title else None
    )

    return {
        "document_name": path.name,
        "document_title": title,
        "parser": "unstructured",
        "elements": extract_html_elements(html)
    }
