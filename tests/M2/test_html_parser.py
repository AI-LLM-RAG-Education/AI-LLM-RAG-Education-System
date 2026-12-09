
import pytest
from app.ingestion.html_parser import (
    parse_html,
    load_html,
    partition_html,
    extract_html_elements,
    extract_html_tables,
)


HTML_DIR = "documents/html/"


def test_fastapi_html():
    result = parse_html(HTML_DIR + "FastAPI - FastAPI.html")
    assert len(result["elements"]) > 0


def test_chroma_html():
    result = parse_html(
        HTML_DIR + "Chroma - open-source search infrastructure for AI.html"
    )
    assert len(result["elements"]) > 0


def test_langchain_html():
    result = parse_html(
        HTML_DIR + "Home - Docs by LangChain.html"
    )
    assert len(result["elements"]) > 0


def test_empty_vvit_html():
    result = parse_html(HTML_DIR + "VVIT University.html")
    assert result["elements"] == []


def test_output_structure():
    result = parse_html(HTML_DIR + "FastAPI - FastAPI.html")

    assert "document_name" in result
    assert result["parser"] == "unstructured"
    assert isinstance(result["elements"], list)

    for element in result["elements"]:
        assert "type" in element
        assert element["page_number"] == []
        assert "docling_level" in element


def test_heading_extraction(tmp_path):
    file = tmp_path / "heading.html"
    file.write_text("<html><body><h1>Introduction</h1></body></html>")

    result = parse_html(file)

    assert any(
        e["type"] == "Heading" and e["text"] == "Introduction"
        for e in result["elements"]
    )


def test_paragraph_extraction(tmp_path):
    file = tmp_path / "paragraph.html"
    file.write_text(
        "<html><body><p>Python is a popular programming language."
        "</p></body></html>"
    )

    result = parse_html(file)

    assert any(
        e["type"] == "Paragraph"
        and "Python" in e["text"]
        for e in result["elements"]
    )


def test_list_extraction(tmp_path):
    file = tmp_path / "list.html"
    file.write_text(
        "<html><body><ul><li>Python</li>"
        "<li>Java</li></ul></body></html>"
    )

    result = parse_html(file)

    assert any(
        e["type"] == "ListItem"
        for e in result["elements"]
    )


def test_table_extraction(tmp_path):
    file = tmp_path / "table.html"
    file.write_text("""
    <html><body>
        <table>
            <tr><th>Subject</th><th>Credits</th></tr>
            <tr><td>Python</td><td>3</td></tr>
        </table>
    </body></html>
    """)

    result = parse_html(file)
    tables = [
        e for e in result["elements"]
        if e["type"] == "Table"
    ]

    assert len(tables) == 1
    assert tables[0]["columns"] == ["Subject", "Credits"]
    assert tables[0]["rows"] == [["Python", "3"]]


def test_unnecessary_content_removed(tmp_path):
    file = tmp_path / "clean.html"
    file.write_text("""
    <html><body>
        <nav>Navigation menu</nav>
        <h1>Course Information</h1>
        <script>HiddenScript</script>
        <footer>Footer content</footer>
    </body></html>
    """)

    result = parse_html(file)
    text = " ".join(
        e.get("text", "") for e in result["elements"]
    )

    assert "Course Information" in text
    assert "Navigation menu" not in text
    assert "HiddenScript" not in text
    assert "Footer content" not in text


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        parse_html("documents/html/nonexistent.html")


def test_unsupported_format(tmp_path):
    file = tmp_path / "sample.txt"
    file.write_text("Test content")

    with pytest.raises(ValueError):
        parse_html(file)


def test_empty_html(tmp_path):
    file = tmp_path / "empty.html"
    file.write_text("<html><body></body></html>")

    assert parse_html(file)["elements"] == []



def test_title_and_heading_hierarchy(tmp_path):
    file = tmp_path / "hierarchy.html"

    file.write_text("""
    <html>
        <head><title>Course Information</title></head>
        <body>
            <h1>Computer Science</h1>
            <h2>Programming</h2>
            <h3>Python</h3>
        </body>
    </html>
    """, encoding="utf-8")

    result = parse_html(file)

    assert result["document_title"] == "Course Information"

    headings = [
        e for e in result["elements"]
        if e["type"] == "Heading"
    ]

    assert [e["text"] for e in headings] == [
        "Computer Science", "Programming", "Python"
    ]

    assert [e["docling_level"] for e in headings] == [0, 1, 2]


def test_malformed_html(tmp_path):
    file = tmp_path / "malformed.html"

    file.write_text("""
    <html>
    <body>
        <h1>Course Information</h1>
        <p>Python is a programming language.
    """, encoding="utf-8")

    result = parse_html(file)

    assert len(result["elements"]) > 0
    assert any(
        "Python" in e.get("text", "")
        for e in result["elements"]
    )


def test_unstructured_parsing_error(tmp_path, monkeypatch):
    file = tmp_path / "error.html"
    file.write_text("<html><body><h1>Python</h1></body></html>")

    def mock_error(*args, **kwargs):
        raise ValueError("Simulated parsing error")

    monkeypatch.setattr(
        "app.ingestion.html_parser.partition_html",
        mock_error
    )

    with pytest.raises(
        RuntimeError,
        match="Unstructured HTML parsing failed"
    ):
        parse_html(file)


def test_table_without_headers(tmp_path):
    file = tmp_path / "no_headers.html"

    file.write_text("""
    <table>
        <tr><td>Python</td><td>3</td></tr>
        <tr><td>Java</td><td>4</td></tr>
    </table>
    """, encoding="utf-8")

    result = parse_html(file)
    tables = [e for e in result["elements"]
              if e["type"] == "Table"]

    assert len(tables) == 1
    assert tables[0]["columns"] == ["Column_1", "Column_2"]
    assert tables[0]["rows"] == [["Python", "3"], ["Java", "4"]]


def test_table_multiple_rows(tmp_path):
    file = tmp_path / "multiple_rows.html"

    file.write_text("""
    <table>
        <tr><th>Subject</th><th>Credits</th></tr>
        <tr><td>Python</td><td>3</td></tr>
        <tr><td>Java</td><td>4</td></tr>
        <tr><td>DBMS</td><td>5</td></tr>
    </table>
    """, encoding="utf-8")

    result = parse_html(file)
    tables = [e for e in result["elements"]
              if e["type"] == "Table"]

    assert tables[0]["columns"] == ["Subject", "Credits"]
    assert tables[0]["rows"] == [
        ["Python", "3"],
        ["Java", "4"],
        ["DBMS", "5"]
    ]


def test_table_empty_cells(tmp_path):
    file = tmp_path / "empty_cells.html"

    file.write_text("""
    <table>
        <tr><th>Subject</th><th>Credits</th></tr>
        <tr><td>Python</td><td></td></tr>
    </table>
    """, encoding="utf-8")

    result = parse_html(file)
    tables = [e for e in result["elements"]
              if e["type"] == "Table"]

    assert tables[0]["rows"] == [["Python", ""]]


def test_table_merged_cells(tmp_path):
    file = tmp_path / "merged_cells.html"

    file.write_text("""
    <table>
        <tr><th>Course</th><th>Subject</th></tr>
        <tr><td rowspan="2">CSE</td><td>Python</td></tr>
        <tr><td>Java</td></tr>
        <tr><td colspan="2">Completed</td></tr>
    </table>
    """, encoding="utf-8")

    result = parse_html(file)
    tables = [e for e in result["elements"]
              if e["type"] == "Table"]

    assert tables[0]["rows"] == [
        ["CSE", "Python"],
        ["CSE", "Java"],
        ["Completed", "Completed"]
    ]


def test_table_thead_tbody(tmp_path):
    file = tmp_path / "structured_table.html"

    file.write_text("""
    <table>
        <thead>
            <tr><th>Subject</th><th>Credits</th></tr>
        </thead>
        <tbody>
            <tr><td>Python</td><td>3</td></tr>
        </tbody>
    </table>
    """, encoding="utf-8")

    result = parse_html(file)
    tables = [e for e in result["elements"]
              if e["type"] == "Table"]

    assert tables[0]["columns"] == ["Subject", "Credits"]
    assert tables[0]["rows"] == [["Python", "3"]]


def test_multiple_headings_preserve_order(tmp_path):
    file = tmp_path / "sections.html"
    file.write_text("""<html><body>
        <h1>Course</h1><p>Overview text.</p>
        <h2>Attendance</h2><p>Maintain 75 percent attendance.</p>
        <h3>Exceptions</h3><p>Submit a valid request.</p>
    </body></html>""")
    elements = parse_html(file)["elements"]
    texts = [element["text"] for element in elements if "text" in element]
    assert texts.index("Course") < texts.index("Overview text.")
    assert texts.index("Overview text.") < texts.index("Attendance")
    assert texts.index("Attendance") < texts.index("Maintain 75 percent attendance.")
    assert texts.index("Maintain 75 percent attendance.") < texts.index("Exceptions")


def test_malformed_html_recovers(tmp_path):
    file = tmp_path / "broken.html"
    file.write_text("<html><body><h1>Broken page<p>Recovered paragraph")
    result = parse_html(file)
    texts = [e.get("text", "") for e in result["elements"]]
    assert any("Broken page" in text for text in texts)
    assert any("Recovered paragraph" in text for text in texts)


def test_nested_sections_keep_content_order(tmp_path):
    file = tmp_path / "nested.html"
    file.write_text("""<html><body><main><section><h1>Main</h1><p>Intro</p>
        <section><h2>Subsection</h2><p>Details</p></section>
        </section></main></body></html>""")
    result = parse_html(file)["elements"]
    texts = [e.get("text", "") for e in result]
    assert texts.index("Main") < texts.index("Intro")
    assert texts.index("Intro") < texts.index("Subsection")
    assert texts.index("Subsection") < texts.index("Details")


def test_partition_html_accepts_text():
    elements = partition_html(text="<html><body><h1>Test title</h1></body></html>")
    assert len(elements) > 0


def test_extract_html_tables_returns_records(tmp_path):
    file = tmp_path / "table.html"
    file.write_text("""<html><body><table><tr><th>Key</th><th>Value</th></tr>
        <tr><td>A</td><td>1</td></tr></table></body></html>""")
    partitions = partition_html(text=load_html(file))
    tables = extract_html_tables(partitions)
    assert len(tables) == 1
    assert tables[0]["columns"] == ["Key", "Value"]
    assert tables[0]["rows"] == [["A", "1"]]
