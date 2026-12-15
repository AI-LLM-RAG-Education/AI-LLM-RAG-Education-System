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
- `course`: Required, non-empty course or subject associated with the document.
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
2. Whether required columns exist after trimming and case normalization.
3. Whether normalized column names are duplicated.
4. Whether required metadata fields, including `course`, are populated.
5. Whether document IDs or resolved source paths are duplicated.
6. Whether document files exist.
7. Whether file extensions are supported.
8. Whether filenames match their source paths.
9. Whether files are empty or unreadable.
10. Whether PDF and Office documents have valid structures where possible.

Different documents may share a filename when their full source paths differ.
An exact source-path match is used for metadata lookup; filename-only lookup
fails with an ambiguity error when more than one document has that filename.

## 7. Testing

Automated tests are implemented in:

`tests/M2/test_document_validator.py`,
`tests/M2/test_manifest_validation.py`,
`tests/M2/test_metadata.py`, and
`tests/M2/test_normalizer.py`.

They cover manifest headers and references, document and course validation,
page-number normalization, parser output normalization, unit-heading context,
table preservation/rejection, and JSONL validation.

## 8. Collection Validation Result

The actual document manifest was validated successfully.

**Validation result:** Successful.

**Total documents:** 18.

## 9. Conclusion

The educational document collection has been organized and validated successfully. The manifest provides structured metadata for the collected documents.

This dataset is ready to be used as input for the next stages of the Knowledge-Base Ingestion pipeline, including document parsing and preprocessing.