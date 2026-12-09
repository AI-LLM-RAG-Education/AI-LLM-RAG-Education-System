
from pathlib import Path
from docling.document_converter import DocumentConverter


# Supported document formats
SUPPORTED_FORMATS = {
    ".pdf",
    ".docx",
    ".pptx",
    ".html",
    ".htm",
}


def convert_document(file_path):
    """
    Convert an input document using Docling.

    Args:
        file_path: Path to the input document.

    Returns:
        DoclingDocument containing structured document content.
    """

    path = Path(file_path)

    # Check whether the file exists
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {path}")

    # Check whether the format is supported
    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported document format: {path.suffix}"
        )

    # Initialize Docling
    converter = DocumentConverter()

    # Convert the document
    result = converter.convert(str(path))

    return result.document

def extract_text_elements(doc):
    """
    Extract headings, paragraphs, list items and code
    from a DoclingDocument.
    """

    elements = []

    for item, level in doc.iterate_items():

        label = str(getattr(item, "label", ""))

        # Skip tables and pictures here.
        # They will be handled separately.
        if label not in {
            "section_header",
            "text",
            "list_item",
            "code",
        }:
            continue

        # Extract page numbers from provenance
        page_numbers = [
            prov.page_no
            for prov in getattr(item, "prov", [])
            if getattr(prov, "page_no", None) is not None
        ]

        # Map Docling labels to our output types
        type_mapping = {
            "section_header": "Heading",
            "text": "Paragraph",
            "list_item": "ListItem",
            "code": "Code",
        }

        element = {
            "type": type_mapping[label],
            "text": getattr(item, "text", ""),
            "page_number": page_numbers,
            "docling_level": level,
        }

        elements.append(element)

    return elements

def extract_tables(doc):
    """
    Extract tables while preserving rows and columns.
    """

    tables = []

    for item, level in doc.iterate_items():

        label = str(getattr(item, "label", ""))

        if label != "table":
            continue

        # Convert the Docling table into a DataFrame
        dataframe = item.export_to_dataframe(doc=doc)

        # Replace missing values and convert cells to strings
        dataframe = dataframe.fillna("").astype(str)

        # Extract page numbers
        page_numbers = [
            prov.page_no
            for prov in getattr(item, "prov", [])
            if getattr(prov, "page_no", None) is not None
        ]

        table_element = {
            "type": "Table",
            "page_number": page_numbers,
            "columns": [str(column) for column in dataframe.columns],
            "rows": dataframe.values.tolist(),
            "docling_level": level
        }

        tables.append(table_element)

    return tables

def extract_document_elements(doc):
    """
    Extract text elements and tables in document reading order.
    """

    elements = []

    type_mapping = {
        "section_header": "Heading",
        "text": "Paragraph",
        "list_item": "ListItem",
        "code": "Code",
    }

    for item, level in doc.iterate_items():

        label = str(getattr(item, "label", ""))

        # Extract page information
        page_numbers = [
            prov.page_no
            for prov in getattr(item, "prov", [])
            if getattr(prov, "page_no", None) is not None
        ]

        # Handle tables separately
        if label == "table":

            dataframe = item.export_to_dataframe(doc=doc)
            dataframe = dataframe.fillna("").astype(str)

            element = {
                "type": "Table",
                "page_number": page_numbers,
                "columns": [
                    str(column) for column in dataframe.columns
                ],
                "rows": dataframe.values.tolist(),
                "docling_level": level,
            }

        # Handle headings, paragraphs, lists and code
        elif label in type_mapping:

            element = {
                "type": type_mapping[label],
                "text": getattr(item, "text", ""),
                "page_number": page_numbers,
                "docling_level": level,
            }

        else:
            # Ignore unsupported elements for now
            continue

        elements.append(element)

    return elements


def parse_document(file_path):
    """
    Convert a document and return its structured content.
    """

    doc = convert_document(file_path)

    return {
        "document_name": Path(file_path).name,
        "elements": extract_document_elements(doc),
    }



