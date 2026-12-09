
import pytest
from app.ingestion.html_parser import parse_html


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
