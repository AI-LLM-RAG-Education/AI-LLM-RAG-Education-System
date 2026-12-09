# HTML Ingestion and Parser

## 1. Overview

The HTML parser is part of the document ingestion module of the AI-LLM-RAG Education System.

It reads HTML documents, removes unnecessary elements, extracts meaningful content, and converts the extracted information into a structured format suitable for downstream processing and Retrieval-Augmented Generation (RAG).

## 2. Libraries Used

- **BeautifulSoup4:** Parses HTML and removes unwanted tags.
- **Unstructured:** Partitions HTML into semantic elements such as titles, headings, paragraphs, lists, and tables.
- **Pathlib:** Handles file paths and file validation.
- **Pytest:** Tests the parser functions.

## 3. Implementation

The implementation is available in:

`app/ingestion/html_parser.py`

### 3.1 load_html(file_path)

- Checks whether the file exists.
- Validates the HTML file extension.
- Reads the HTML content.
- Removes unwanted tags such as scripts, styles, navigation bars, footers, and iframes.
- Returns cleaned HTML markup.

### 3.2 partition_html(file_path)

Uses the Unstructured HTML partitioning functionality to divide HTML content into meaningful elements.

It can also accept HTML markup directly through its `text` argument.

### 3.3 extract_html_elements(elements)

Extracts meaningful content and maps Unstructured categories into the project's common format:

- Title and Header → Heading
- NarrativeText and Text → Paragraph
- ListItem → ListItem
- CodeSnippet → Code
- Table → Table

The original element order is preserved. Available metadata, such as heading depth and page number, is retained.

### 3.4 extract_html_tables(elements)

Extracts tables separately and represents them using:

- Column names
- Row values
- Original table text
- Available metadata

### 3.5 parse_html(file_path)

Runs the complete HTML parsing pipeline and returns the document name, parser name, and extracted elements.

## 4. Output Structure

The parser returns a dictionary with the following structure:

```python
{
    "document_name": "sample.html",
    "parser": "unstructured",
    "elements": [
        {
            "type": "Heading",
            "text": "Introduction",
            "metadata": {}
        },
        {
            "type": "Paragraph",
            "text": "This is sample content.",
            "metadata": {}
        }
    ]
}
```

Table elements also contain `columns` and `rows` fields.

## 5. Testing

Test file:

`tests/M2/test_html_parser.py`

Run the tests using:

```bash
python -m pytest tests/M2/test_html_parser.py -v
```

The tests cover:

1. Loading a valid HTML file.
2. Removing script and style tags.
3. Handling missing files.
4. Rejecting unsupported file extensions.
5. Partitioning HTML markup.
6. Handling empty HTML input.
7. Validating partitioning arguments.
8. Preserving heading order.
9. Extracting nested sections.
10. Extracting HTML tables.
11. Returning the expected document structure.
12. Handling malformed HTML.

## 6. Limitations

- The parser processes HTML content available in the file.
- It does not execute JavaScript.
- Dynamically rendered website content may not be available in the original HTML source.
- Images and other non-text content are not extracted by this implementation.

## 7. Result

The HTML ingestion module converts static HTML documents into structured elements while preserving their order and available metadata. The extracted information can be used by the subsequent document-processing and RAG pipeline.