# M2 – HTML Document Parsing Using Unstructured

## 1. Introduction

The objective of this module is to extract structured information from HTML documents for the AI-LLM-RAG Student-Centric Education System using the Unstructured library.

## 2. Technology Used

- Python
- Unstructured
- BeautifulSoup
- Pytest

## 3. Implementation

The HTML parser is implemented in `app/ingestion/html_parser.py`.

The module performs the following operations:

- Loads HTML and HTM documents.
- Removes unnecessary content such as scripts, styles, navigation menus and footers.
- Extracts headings, paragraphs, lists and tables using Unstructured.
- Converts extracted content into Docling-compatible structured output.
- Handles missing files, unsupported formats and empty HTML documents.

## 4. Functions Implemented

| Function | Description |
|---|---|
| `load_html()` | Loads and cleans HTML documents. |
| `extract_table()` | Extracts table columns and rows. |
| `extract_html_elements()` | Extracts and classifies HTML elements using Unstructured. |
| `parse_html()` | Returns the complete structured document output. |

## 5. Output Structure

The parser returns the following fields:

- `document_name`: Original document filename.
- `parser`: Unstructured parser identifier.
- `elements`: List of extracted structured elements.
- `type`: Element classification.
- `text`: Extracted textual content.
- `page_number`: Empty list because HTML has no fixed page numbers.
- `docling_level`: Approximate hierarchy level derived from Unstructured metadata.
- `columns` and `rows`: Structured table information.

The output follows the existing Docling and PyMuPDF parser structure for downstream integration.

## 6. Document Extraction Results

The parser was executed on the four existing project HTML documents.

| Document | Extracted Elements |
|---|---:|
| Chroma | 204 |
| FastAPI | 202 |
| LangChain | 46 |
| VVIT University | 0 |
| **Total** | **452** |

## 7. Testing

Automated tests are implemented in `tests/M2/test_html_parser.py`.

The test suite covers:

- All four existing HTML documents.
- Output structure compatibility.
- Heading extraction.
- Paragraph extraction.
- List extraction.
- Table extraction.
- Removal of unnecessary HTML content.
- Missing files.
- Unsupported formats.
- Empty HTML documents.

**Test result: 13 passed, 0 failed.**

Run the tests from the project root using:

`python -m pytest tests/M2/test_html_parser.py -v`

## 8. Limitations

- JavaScript-generated content is not rendered by the parser.
- The existing VVIT University HTML document contains an empty application shell and therefore returns zero elements.
- Complex tables containing merged cells may require additional processing.
- Heading hierarchy is an approximation of the Docling hierarchy.

## 9. Integration

The HTML parser provides structured output for subsequent metadata normalization and knowledge-base ingestion.

The pipeline integration module can import and call `parse_html()` for HTML documents. Existing Docling and PyMuPDF implementations remain unchanged. Full pipeline integration is pending.

## 10. Conclusion

The Unstructured HTML parser has been implemented and tested successfully. It extracted 452 structured elements from the existing project HTML documents, and all 13 automated test cases passed.

**Implemented by:** Sk. Baji Vali

**Branch:** feature/m2-baji-html


## 11. Additional Parser Improvements

- Extracted the HTML document title.
- Preserved H1, H2 and H3 heading hierarchy.
- Maintained the common JSON output structure.
- Added malformed HTML handling.
- Added Unstructured parsing exception handling.
- Improved table extraction for:
  - Tables without headers
  - Multiple rows
  - Empty cells
  - Rowspan and colspan
  - Thead and tbody structures

The automated test suite has been extended from
13 to 21 test cases.
