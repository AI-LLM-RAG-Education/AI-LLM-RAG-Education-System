# M2 – Educational Document Collection and Validation

## 1. Overview

This module prepares and validates educational documents for the Knowledge-Base Ingestion component of the AI-LLM RAG Education System.

The collected documents provide source material for document parsing, chunking, embedding generation, and retrieval-augmented question answering.

## 2. Document Collection

A total of 18 documents have been collected and organized into five categories.

| Category | Number of Documents |
|---|---:|
| Syllabus | 4 |
| Regulations | 3 |
| Notes | 5 |
| HTML Documentation | 4 |
| Presentations | 2 |
| **Total** | **18** |

## 3. Folder Structure

```text
documents/
├── document_manifest.csv
├── syllabus/
├── regulations/
├── notes/
├── html/
└── presentations/
```

## 4. Manifest Description

The file `documents/document_manifest.csv` maintains metadata for every collected document.

The manifest contains the following fields:

- `document_id`: Unique identifier for each document.
- `filename`: Original document filename.
- `course`: Course or subject associated with the document.
- `document_type`: Category of the document.
- `source_path`: Relative path to the document.
- `file_type`: Document format, such as PDF, DOCX, PPTX, or HTML.

## 5. Supported File Formats

The document validator supports:

- PDF
- DOCX
- PPTX
- HTML and HTM
- Markdown (MD)

## 6. Document Validation

The validator is implemented in:

`app/ingestion/document_validator.py`

It checks:

1. Whether the manifest exists.
2. Whether all required manifest columns are present.
3. Whether required metadata fields are populated.
4. Whether document IDs are duplicated.
5. Whether document entries are duplicated.
6. Whether document files exist.
7. Whether file extensions are supported.
8. Whether files are empty or unreadable.
9. Whether PDF and Office documents have valid structures where possible.

## 7. Testing

Automated tests are implemented in:

`tests/M2/test_document_validator.py`

The following six test cases passed:

- Valid PDF document.
- Missing PDF document.
- Empty document.
- Unsupported file extension.
- Missing course metadata.
- Duplicate document entry.

**Test result:** 6 passed.

## 8. Collection Validation Result

The actual document manifest was validated successfully.

**Validation result:** Successful.

**Total documents:** 18.

## 9. Conclusion

The educational document collection has been organized and validated successfully. The manifest provides structured metadata for the collected documents.

This dataset is ready to be used as input for the next stages of the Knowledge-Base Ingestion pipeline, including document parsing and preprocessing.