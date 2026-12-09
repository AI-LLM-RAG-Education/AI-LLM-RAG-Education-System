
import pytest

from app.ingestion.html_parser import parse_html, parse_html_file


def test_simple_html():
    html = "<h1>Java</h1><p>Java is a programming language.</p>"

    result = parse_html(html, "java.html")

    assert len(result) >= 2
    assert any(item["category"] == "heading" for item in result)
    assert any(item["category"] == "paragraph" for item in result)


def test_multiple_headings():
    html = "<h1>Programming</h1><h2>Python</h2><h3>Java</h3>"

    result = parse_html(html)

    headings = [item for item in result if item["category"] == "heading"]

    assert len(headings) >= 2


def test_table_extraction():
    html = """
    <table>
        <tr><th>Name</th><th>Age</th></tr>
        <tr><td>Ravi</td><td>21</td></tr>
    </table>
    """

    result = parse_html(html)

    assert any(item["category"] == "table" for item in result)


def test_nested_sections():
    html = """
    <section>
        <h1>Computer Science</h1>
        <section>
            <h2>Programming</h2>
            <p>Programming teaches problem solving.</p>
        </section>
    </section>
    """

    result = parse_html(html)

    assert any(item["text"] == "Computer Science" for item in result)
    assert any(item["text"] == "Programming" for item in result)
    assert any(item["category"] == "paragraph" for item in result)


def test_empty_html():
    assert parse_html("") == []
    assert parse_html("   ") == []


def test_malformed_html():
    html = "<html><body><h1>Java</h1><p>Missing closing tags"

    result = parse_html(html)

    assert len(result) >= 1
    assert any("Java" in item["text"] for item in result)


def test_parse_html_file(tmp_path):
    html_file = tmp_path / "sample.html"

    html_file.write_text(
        "<h1>Sample</h1><p>Example text.</p>",
        encoding="utf-8",
    )

    result = parse_html_file(html_file)

    assert len(result) >= 1
    assert result[0]["document_name"] == "sample.html"
    assert result[0]["source"] == str(html_file)


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        parse_html_file("missing_file.html")
