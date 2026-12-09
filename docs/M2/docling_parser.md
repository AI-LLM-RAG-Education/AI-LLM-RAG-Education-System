
# M2.1 - Primary Document Parsing using Docling

## 1. Introduction

The objective of M2.1 is to implement a primary document
parsing module using Docling for the AI-LLM RAG Education
System.

The parser converts educational documents into structured
elements that can be used by downstream RAG components.

## 2. Technology Used

- Python
- Docling
- Pytest

## 3. Supported Document Formats

The parser supports:

- PDF
- DOCX
- PPTX
- HTML

## 4. Document Conversion

Docling's DocumentConverter is used to process input
documents and convert them into a structured document
representation.

The conversion process identifies document elements
and preserves their order and available metadata.

## 5. Structured Element Extraction

The parser extracts the following elements:

### Headings
Identifies section headings and their hierarchy levels.

### Paragraphs
Extracts textual content from document paragraphs.

### List Items
Preserves individual list entries.

### Tables
Extracts table columns and rows while preserving
their tabular structure.

### Page Information
Preserves the original page information available
in Docling's document provenance.

## 6. Output Structure

Each extracted element contains relevant information.

Examples include:

- type
- text or table data
- page_number
- docling_level

The complete parser output also contains the
document name and extracted elements.

## 7. Error Handling

The parser handles:

- Missing documents using FileNotFoundError.
- Unsupported file formats using ValueError.
- Document conversion errors through exception handling.

## 8. Testing

Automated tests are implemented using Pytest.

The test suite covers:

- PDF conversion
- Page information
- Table extraction
- DOCX conversion
- PPTX conversion
- HTML conversion
- Missing files
- Unsupported formats

## 9. Integration

The structured output is intended for integration
with the downstream RAG ingestion pipeline.

The output format should be coordinated with the
other M2 module developers.

## 10. Conclusion

The M2.1 module provides primary document parsing
using Docling and extracts structured content from
multiple educational document formats.
