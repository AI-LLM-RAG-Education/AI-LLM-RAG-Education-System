# HTML Document Parser

## Overview
This module extracts meaningful content from HTML documents
using the Unstructured library.

## File Location
`app/ingestion/html_parser.py`

## Main Functions

### 1. parse_html()
Parses HTML content provided as a string.

Parameters:
- html_content: HTML content.
- document_name: Name of the document.
- source: Source information.

Returns a list of structured elements.

### 2. parse_html_file()
Reads and parses an HTML file.

Parameter:
- file_path: Path of the HTML file.

Raises FileNotFoundError if the file does not exist.

## Extracted Element Categories

- heading: Titles and headers.
- paragraph: Narrative text.
- table: Tables.
- list_item: List items.
- text: Other text elements.
- other: Remaining element types.

## Output Format

Each extracted element contains:

- element_type
- category
- text
- document_name
- source

## Error Handling

- Empty HTML returns an empty list.
- Malformed HTML is processed where possible.
- Missing files raise FileNotFoundError.
- Non-string HTML input raises TypeError.

## Running Tests

Run this command from the project root:

```bash
python -m pytest tests/M2/test_html_parser.py -v