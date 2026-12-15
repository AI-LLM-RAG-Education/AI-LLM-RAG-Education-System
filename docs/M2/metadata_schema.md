# M2.3 Metadata Extraction and Normalization

## Purpose and boundary

The normalizer runs after a parser. It standardizes parser elements and adds
document metadata; it does not parse source files, split retrieval chunks,
create embeddings, or update the vector store.

The repository currently has Docling and PyMuPDF parser adapters. The
normalization interface also accepts Baji's Unstructured HTML parser output.
Parser-specific extraction stays in each parser; the normalizer only consumes
its ordered element results.

## Standardized records

Every standardized record contains these required knowledge-base fields:

| Key | Meaning |
| --- | --- |
| `course` | Course name from the manifest, or `null` when no unique manifest match supplies it |
| `unit` | Most recent explicitly typed unit/chapter/module heading, or `null` |
| `document` | Document filename; this must be non-empty text |
| `page` | 1-based page number, list of page numbers, or `null` |
| `content` | Text for a parser element, or a JSON-encoded table representation |

**Required means the key must exist, not that every value must be non-null.**
`course`, `unit`, and `page` may legitimately be `null`; the normalizer does
not invent values when a parser or manifest cannot establish them. A manifest
row must provide a non-empty course value. If no manifest entry can be matched,
the normalized course remains `null` and metadata validation reports it as
unknown. Matching a manifest row with a blank course raises a validation
error. `document` must be a non-empty filename and `content` must be
meaningful non-empty content.

The normalized record also contains traceability fields:

| Key | Meaning |
| --- | --- |
| `document_id` | Manifest identifier, or `null` if there is no unique match |
| `element_type` | Original parser element type, such as `Title` or `Table` |
| `parser_name` | Parser label supplied in output, or its adapter name |
| `source_path` | Manifest source path when matched; otherwise the supplied path |

`document_id` may be `null`. `parser_name` and `source_path` must be non-empty.
`element_type` is retained to distinguish headings, paragraphs, list items,
and tables after normalization.

## Parser and normalizer interface

The Docling, PyMuPDF, and Unstructured adapters share the same call shape:

```python
normalize_docling_output(parsed_output, source_path, manifest_path)
normalize_pymupdf_output(parsed_output, source_path, manifest_path)
normalize_unstructured_output(parsed_output, source_path, manifest_path)
```

`source_path` is the original source document path. `manifest_path` is
optional and defaults to `documents/document_manifest.csv`.

Docling and PyMuPDF expect a mapping with an ordered `elements` list. Elements
may contain a type, text, page number(s), and table rows/columns. PyMuPDF's
current parser labels extracted text as `Paragraph` and does not provide
heading types or hierarchy. Unit detection does not reclassify its paragraph
strings. Docling section headers are emitted as `Heading` elements with their
text, page provenance, and `docling_level`.

Unstructured accepts either `{"elements": [...]}` or the ordered element
sequence returned by a partition function. Batch results are accepted as a
sequence of per-document mappings (each containing `document_name` and
`elements`) or as nested per-document element sequences. For a batch, pass the
directory containing the source documents or one source path per document.
Nested element batches use each group's filename metadata to resolve source
paths when a directory is supplied. Every batch document must contain at least
one element; an empty document raises `ValueError` with its document name
instead of being silently omitted or receiving fabricated content. Element
mappings and element objects with `to_dict()` (or ordinary type/text/metadata
attributes) are accepted. The Unstructured category is kept in `element_type`;
`Title` acts as a heading,
`NarrativeText` and `Text` remain text elements, `ListItem` remains a list
item, and `Table` remains a table. Page and filename information is read from
the element's `metadata` when available (`page_number`, `filename`,
`file_name`, or `text_as_html`).

For example:

```python
from app.ingestion.normalizer import (
    normalize_docling_output,
    normalize_pymupdf_output,
    normalize_unstructured_output,
    write_jsonl,
)

records = normalize_unstructured_output(
    partitioned_elements, source_path, manifest_path
)
write_jsonl(records, output_path)
```

The parser output's non-empty `parser` value is retained. Otherwise the adapter
name is used (`docling`, `pymupdf`, or `unstructured`). All three functions
produce the same record fields, so the ingestion pipeline can select a
normalizer by parser without converting parser elements itself. No
`ingestion_pipeline.py` exists on this branch yet; the pipeline owner should
pass the correct manifest path and source path to these functions and send the
returned records to `write_jsonl()`.

## Unit-heading detection

Only explicitly typed heading elements can establish or change unit context.
The normalizer recognizes heading signals in type, element type, category, or
label fields (including those nested in parser metadata), and an explicit
`is_heading: true` flag. Supported parser types include Docling's normalized
`Heading`/`section_header` and Unstructured `Title`/heading categories.
Heading text must begin with a supported label, such as `Unit 1`, `UNIT 1`,
`UNIT-I`, `Unit I – Introduction`, `Unit 2: Data Structures`, `Chapter 1`, or
`Module 1`. Arabic and Roman numeral labels are normalized (`Unit 1`,
`Unit I`) while the original heading text remains in `content`.

A heading updates the context for subsequent elements until another supported
unit/chapter/module heading appears. Ordinary `Paragraph`, `Text`, or
`NarrativeText` content is never scanned for unit mentions. If no typed
heading establishes a value, `unit` remains `null`. Context starts unset for
each document. The current PyMuPDF parser does not identify headings and emits
paragraphs, so those paragraphs do not establish unit context.

## Table preservation

Tables are serialized in `content` as compact JSON with a stable `columns` and
`rows` shape. Structured rows/cells are used even if the table's `text` is
empty. HTML tables are read from element HTML or Unstructured
`metadata.text_as_html`; header cells become `columns` and data rows become
`rows`. Parser-specific table objects, `table_data`, `rows`, `cells`, and
`columns` are also accepted.

Tables without rows, columns, or non-empty text are represented as:

```json
{"columns":[],"rows":[]}
```

That representation is not considered a valid knowledge-base record:
`validate_metadata()` rejects it, and `write_jsonl()` will not write it.
Structured rows/cells remain valid even if the table's separate text field is
empty. Plain table text that cannot be parsed into cells remains available as
a `text` member in the table JSON rather than being discarded.

## Normalized JSON examples

An Unstructured title followed by narrative text:

```json
{"document_id":"D001","course":"Java","unit":"Unit I","document":"JAVA NOTES.pdf","page":2,"content":"Unit I – Introduction","element_type":"Title","parser_name":"unstructured","source_path":"documents/notes/JAVA NOTES.pdf"}
{"document_id":"D001","course":"Java","unit":"Unit I","document":"JAVA NOTES.pdf","page":2,"content":"Core concepts are introduced here.","element_type":"NarrativeText","parser_name":"unstructured","source_path":"documents/notes/JAVA NOTES.pdf"}
```

Unknown nullable metadata and a structured table:

```json
{"document_id":null,"course":null,"unit":null,"document":"lecture.html","page":null,"content":"{\"columns\":[\"Topic\",\"Value\"],\"rows\":[[\"Java\",\"17\"]]}","element_type":"Table","parser_name":"unstructured","source_path":"lecture.html"}
```

Table `content` is a string containing JSON, so the outer record remains a
consistent JSONL object regardless of parser.

## Manifest validation

`validate_documents(manifest_path)` returns a list of human-readable errors.
Manifest column names are trimmed and case-folded before required-column
checks. Duplicate names after normalization (for example `Course`, `course`,
and `COURSE`) are errors; conflicting columns are not discarded. The manifest
requires non-empty values for `document_id`, `filename`, `course`,
`document_type`, `source_path`, and `file_type`.

Relative source paths are resolved from the project root before duplicate
checks. Repeated references to the same resolved file are errors; documents
with the same filename at different paths are allowed. Exact paths are
preferred during metadata lookup. A filename-only fallback is allowed only
when the filename is unique; ambiguous matches raise `ValueError`.

The validator also checks for a missing manifest, duplicate document IDs,
invalid filenames, filename/source-path mismatches, unsupported extensions,
`file_type` mismatches, malformed rows, and unreadable source documents.
Messages identify the row and relevant column/document ID wherever
applicable.

`load_manifest()` raises a clear `FileNotFoundError` for a missing manifest and
a `ValueError` for a missing header/required lookup columns or duplicate
column names. Metadata lookup prefers an exact source-path match. Filename
fallback is allowed only for a unique filename; ambiguous matches raise
`ValueError` instead of silently choosing a record.

## Validation and error handling

- Missing required record keys, blank `document`/`content`, invalid pages, or
  missing parser/source trace values are errors from `validate_metadata()`.
- `course`, `unit`, `page`, and `document_id` may be `null`; unknown values are
  reported as warnings and remain `null`.
- Page lists accept positive integers and numeric strings, normalizing the
  strings to integers. Empty and null page lists normalize to `null`; invalid
  or non-positive values raise `ValueError`.
- Empty tables without structured data or non-empty text are validation
  errors. Structured table rows/columns are retained even when `text` is
  empty.
- `write_jsonl()` validates every record before opening the destination. It
  raises `MetadataValidationError` with record-numbered errors rather than
  writing a partial JSONL file.
- Invalid parser structures and invalid page values raise `ValueError`; the
  caller should log/report the source document and parser instead of treating
  the failure as an empty successful result.
- Manifest validation does not choose between duplicate IDs or ambiguous
  filenames.

The M2 tests cover manifest header normalization and path identity, required
metadata, page normalization, structured and empty tables, parser adapters,
heading types/unit context, and JSONL validation.

## Integration handoff

For the ingestion pipeline owner (Bavadeep), call exactly one normalizer after
the selected parser:

```python
if parser_name == "docling":
    records = normalize_docling_output(parsed_output, source_path, manifest_path)
elif parser_name == "pymupdf":
    records = normalize_pymupdf_output(parsed_output, source_path, manifest_path)
elif parser_name == "unstructured":
    records = normalize_unstructured_output(parsed_output, source_path, manifest_path)
else:
    raise ValueError("Unsupported parser: {}".format(parser_name))

write_jsonl(records, jsonl_output_path)
```

The parser must provide the original ordered elements and should set its
`parser` label. The pipeline must pass the document actually parsed (not only
its basename) and the configured manifest path. Normalization preserves table
data, parser labels, element types, page provenance, document identity, and
source path; it does not call or duplicate parser logic.
