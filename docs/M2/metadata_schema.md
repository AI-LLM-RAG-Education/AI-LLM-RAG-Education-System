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
| `course` | Course name from the manifest, or `null` when unknown |
| `unit` | Most recent explicitly typed unit/chapter/module heading, or `null` |
| `document` | Document filename; this must be non-empty text |
| `page` | 1-based page number, list of page numbers, or `null` |
| `content` | Text for a parser element, or a JSON-encoded table representation |

**Required means the key must exist, not that every value must be non-null.**
`course`, `unit`, and `page` may legitimately be `null`; the normalizer does
not invent values when a parser or manifest cannot establish them. `document`
must be a non-empty filename and `content` must be a non-empty string. An
empty table is represented as JSON containing empty `columns` and `rows`, so
the table element remains valid rather than becoming an empty record.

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
current parser labels extracted text as `Paragraph`; unit detection does not
reclassify paragraph strings. If an adapter emits explicit heading types,
those headings are recognized.

Unstructured accepts either `{"elements": [...]}` or the ordered element
sequence returned by a partition function. Element mappings and element
objects with `to_dict()` (or ordinary type/text/metadata attributes) are
accepted. The Unstructured category is kept in `element_type`; `Title` acts as
a heading, `NarrativeText` and `Text` remain text elements, `ListItem` remains
a list item, and `Table` remains a table. Page and filename information is read
from the element's `metadata` when available (`page_number`, `filename`,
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
Recognized types include `Heading`, Docling `section_header`, Unstructured
`Title`, and elements explicitly marked with `is_heading: true`. Heading text
must begin with a supported label, such as `Unit 1`, `UNIT-I`,
`Unit I – Introduction`, `Chapter 1`, or `Module 1`. Arabic and Roman numeral
labels are retained (`Unit 1`, `Unit I`).

A heading updates the context for subsequent elements until another supported
heading appears. Ordinary `Paragraph`, `Text`, or `NarrativeText` content is
never scanned for unit mentions. If no typed heading establishes a value,
`unit` remains `null`. The current PyMuPDF parser does not identify headings
and emits paragraphs, so those paragraphs do not establish unit context.

## Table preservation

Tables are serialized in `content` as compact JSON with a stable `columns` and
`rows` shape. Structured rows/cells are used even if the table's `text` is
empty. HTML tables are read from element HTML or Unstructured
`metadata.text_as_html`; header cells become `columns` and data rows become
`rows`. Parser-specific table objects, `table_data`, `rows`, `cells`, and
`columns` are also accepted.

When a table has no readable text or cells, it is retained as:

```json
{"columns":[],"rows":[]}
```

Plain table text that cannot be parsed into cells remains available as a `text`
member in the table JSON rather than being discarded.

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
It checks for a missing manifest, mandatory columns, duplicate column names,
empty required values, duplicate document IDs and paths, duplicate filenames
that make filename fallback ambiguous, invalid filenames, filename/source-path
mismatches, unsupported extensions, `file_type` mismatches, malformed rows,
and unreadable source documents. Messages identify the row and relevant
column/document ID wherever applicable.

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
- Pages must be positive integers or lists of positive integers.
- `write_jsonl()` validates every record before opening the destination. It
  raises `MetadataValidationError` with record-numbered errors rather than
  writing a partial JSONL file.
- Invalid parser structures and invalid page values raise `ValueError`; the
  caller should log/report the source document and parser instead of treating
  the failure as an empty successful result.
- Manifest validation does not choose between duplicate IDs or ambiguous
  filenames.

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
