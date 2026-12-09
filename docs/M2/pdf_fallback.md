# M2.2 - PDF Fallback Processing using PyMuPDF

## 1. Introduction

The objective of M2.2 is to provide a fallback PDF parser for
the AI-LLM RAG Education System.

The primary parser, Docling (M2.1), may fail on some PDFs or
return too little content. In those cases the PyMuPDF fallback
extracts the content instead, so that no educational document
is lost from the knowledge base.

## 2. Technology Used

- Python
- PyMuPDF
- Tesseract OCR (used through PyMuPDF)
- Pytest

## 3. Architecture

```
PDF -> Docling parser (docling_parser.parse_document)
         |
         |-- conversion succeeded and content is usable --> use Docling output
         |
         |-- conversion failed or content is inadequate
                 |
                 v
        PyMuPDF fallback (pdf_fallback.parse_pdf_fallback)
                 |
                 v
        Structured output (same shape as Docling)
```

File: `app/ingestion/pdf_fallback.py`

## 4. Installation

Python package:

    pip install pymupdf

Tesseract OCR must be installed separately (it is a program, not
a Python package). On Windows install it from the UB Mannheim
build and add `C:\Program Files\Tesseract-OCR` to PATH. Set the
environment variable `TESSDATA_PREFIX` to the `tessdata` folder
inside the Tesseract installation. Check with:

    tesseract --version

OCR is only needed for scanned pages. Text-based PDFs work
without Tesseract.

## 5. Text-based and Scanned PDFs

A text-based PDF stores characters as text, so the text can be
extracted directly. A scanned PDF stores each page only as an
image, so direct extraction returns nothing and OCR (Optical
Character Recognition) is needed to read the text from the image.

## 6. Implementation

| Function                        | Purpose                                    |
| ------------------------------- | ------------------------------------------ |
| `parse_pdf_fallback(file_path)` | Main function. Returns structured content. |
| `extract_page_text(page)`       | Embedded text of one page.                 |
| `extract_tables(page)`          | Tables of one page (columns and rows).     |
| `detect_empty_pages(doc)`       | Page numbers without extractable text.     |
| `extract_with_ocr(page)`        | OCR of one page with Tesseract.            |
| `render_page(page, dpi)`        | Renders a page as an image.                |

How a PDF is processed:

1. The file is checked and opened (errors are described in section 8).
2. Pages are processed one by one.
3. Tables are detected with PyMuPDF `find_tables()`.
4. Text blocks outside the tables are extracted in reading order.
5. If a page has fewer than 20 non-whitespace characters and no
   table, it is treated as scanned. The page is rendered and read
   with Tesseract OCR.
6. Pages that still have no content are marked as empty.

### Page numbers

PyMuPDF counts pages from 0. The parser stores `page.number + 1`,
so every element keeps its original 1-based page number, even
when earlier pages are empty. Like the Docling parser, the page
number is stored as a list, for example `[3]`.

## 7. Output Structure

The output uses the same keys as `docling_parser.parse_document()`:

    {
      "document_name": "Unit 3 IoT.pdf",
      "parser": "pymupdf",
      "elements": [
        {
          "type": "Paragraph",
          "text": "Unit 3 IoT",
          "page_number": [1],
          "docling_level": 0,
          "ocr_used": false
        },
        {
          "type": "Table",
          "page_number": [4],
          "columns": ["Name", "Marks"],
          "rows": [["Asha", "85"]],
          "docling_level": 0
        }
      ],
      "pages": [
        {"page_number": 1, "is_empty": false, "ocr_used": false}
      ]
    }

Notes:

- `document_name` and `elements` match the Docling parser.
- `parser`, `pages` and `ocr_used` are extra keys. Code that only
  reads the Docling keys can ignore them.
- Table elements use `columns` and `rows`, as in Docling. The first
  table row is used as the column header.

## 8. Error Handling

| Situation                       | Result                                       |
| ------------------------------- | -------------------------------------------- |
| File does not exist             | `FileNotFoundError`                          |
| File is not a `.pdf`            | `ValueError`                                 |
| Corrupted, invalid or empty PDF | `PDFFallbackError`                           |
| Password-protected PDF          | `PDFFallbackError`                           |
| Tesseract not installed         | Warning is logged. The page is marked empty. |
| Table detection fails           | Warning is logged. The page has no tables.   |

`PDFFallbackError` is defined in `pdf_fallback.py`.

## 9. Integration with Docling

No existing file was changed. The pipeline owner calls the
fallback when Docling fails or returns no usable elements:

    from app.ingestion.docling_parser import parse_document
    from app.ingestion.pdf_fallback import parse_pdf_fallback

    try:
        result = parse_document(path)
        if not result["elements"]:
            result = parse_pdf_fallback(path)
    except Exception:
        result = parse_pdf_fallback(path)

This snippet is an example only. The rule for deciding that
Docling's output is inadequate is part of the pipeline integration
and is agreed with the other M2 developers.

## 10. Testing

Run from the project root:

    python -m pytest tests/M2/test_pdf_fallback.py -v

The test suite covers:

- Valid PDF and output structure
- Multiple pages and page numbering
- Empty pages and PDFs without extractable text
- Tables
- Scanned PDF with OCR (skipped if Tesseract is not installed)
- Missing, corrupted, empty and encrypted files
- Unsupported formats
- A real project PDF (`documents/notes/Unit 3 IoT.pdf`)

## 11. Limitations

- Headings are not detected. All text becomes `Paragraph`
  elements with `docling_level` 0, because PyMuPDF does not
  identify document structure. Docling does.
- Table detection works best for tables drawn with ruled lines.
  Tables without borders may not be detected. For example,
  no tables are found in `Unit 3 IoT.pdf`, although Docling
  finds them.
- Columns or rows that are empty in every cell are removed.
- OCR accuracy depends on scan quality, and only English
  (`eng`) is used by default.
- The 20-character limit that marks a page as scanned is a
  simple rule. Pages with very little text may be sent to OCR.
- Pages with multiple columns may not be read in perfect order.
- Only PDF files are supported. DOCX, PPTX and HTML are handled
  by Docling.

## 12. Conclusion

The M2.2 module provides a PDF fallback parser based on PyMuPDF.
It extracts text, tables and page information, reads scanned
pages with OCR, handles invalid files, and returns the same
structure as the Docling parser so it can replace Docling output
when needed.
