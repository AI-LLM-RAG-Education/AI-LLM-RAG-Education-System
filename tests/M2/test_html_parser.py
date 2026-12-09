
import pytest

from app.ingestion.html_parser import (
    load_html,
    partition_html,
    extract_html_elements,
    extract_html_tables,
    parse_html,
)


def test_load_html(tmp_path):
    html_file = tmp_path / "sample.html"
    html_file.write_text(
        "<html><body><h1>Hello</h1><p>World</p></body></html>",
        encoding="utf-8",
    )

    html = load_html(html_file)

    assert "Hello" in html
    assert "World" in html


def test_load_html_removes_script_and_style(tmp_path):
    html_file = tmp_path / "sample.html"
    html_file.write_text(
        """
        <html>
            <body>
                <script>alert('test');</script>
                <style>body { color: red; }</style>
                <h1>Welcome</h1>
            </body>
        </html>
        """,
        encoding="utf-8",
    )

    html = load_html(html_file)

    assert "Welcome" in html
    assert "alert" not in html
    assert "color: red" not in html


def test_load_html_file_not_found():
    with pytest.raises(FileNotFoundError):
        load_html("missing_file.html")


def test_load_html_invalid_extension(tmp_path):
    file_path = tmp_path / "sample.txt"
    file_path.write_text("Hello", encoding="utf-8")

    with pytest.raises(ValueError):
        load_html(file_path)


def test_partition_html_from_text():
    html = """
    <html>
        <body>
            <h1>Introduction</h1>
            <p>This is a paragraph.</p>
        </body>
    </html>
    """

    elements = partition_html(text=html)

    assert len(elements) > 0


def test_partition_html_empty_text():
    assert partition_html(text="") == []


def test_partition_html_requires_input():
    with pytest.raises(ValueError):
        partition_html()


def test_partition_html_rejects_both_inputs():
    with pytest.raises(ValueError):
        partition_html(file_path="sample.html", text="<p>Hello</p>")


def test_extract_html_elements_preserves_heading_order():
    html = """
    <h1>First Heading</h1>
    <p>First paragraph.</p>
    <h2>Second Heading</h2>
    <p>Second paragraph.</p>
    """

    elements = partition_html(text=html)
    extracted = extract_html_elements(elements)

    headings = [
        item["text"]
        for item in extracted
        if item["type"] == "Heading"
    ]

    assert headings[:2] == ["First Heading", "Second Heading"]


def test_extract_html_elements_nested_sections():
    html = """
    <section>
        <h1>Main Section</h1>
        <p>Main content.</p>
        <section>
            <h2>Subsection</h2>
            <p>Subsection content.</p>
        </section>
    </section>
    """

    elements = partition_html(text=html)
    extracted = extract_html_elements(elements)

    texts = [item["text"] for item in extracted]

    assert "Main Section" in texts
    assert "Subsection" in texts
    assert "Main content." in texts
    assert "Subsection content." in texts


def test_extract_html_tables():
    html = """
    <table>
        <tr>
            <th>Name</th>
            <th>Course</th>
        </tr>
        <tr>
            <td>Ravi</td>
            <td>Computer Science</td>
        </tr>
    </table>
    """

    elements = partition_html(text=html)
    tables = extract_html_tables(elements)

    assert len(tables) >= 1
    assert "Name" in tables[0]["columns"]
    assert "Course" in tables[0]["columns"]


def test_parse_html_returns_document_structure(tmp_path):
    html_file = tmp_path / "document.html"
    html_file.write_text(
        """
        <html>
            <body>
                <h1>AI Education</h1>
                <p>Learning with AI.</p>
            </body>
        </html>
        """,
        encoding="utf-8",
    )

    result = parse_html(html_file)

    assert result["document_name"] == "document.html"
    assert result["parser"] == "unstructured"
    assert isinstance(result["elements"], list)
    assert len(result["elements"]) > 0


def test_parse_malformed_html(tmp_path):
    html_file = tmp_path / "malformed.html"
    html_file.write_text(
        "<html><body><h1>Unclosed heading<p>Some content",
        encoding="utf-8",
    )

    result = parse_html(html_file)

    assert isinstance(result["elements"], list)
    assert len(result["elements"]) > 0
