"""Reading uploads."""

import pymupdf
import pytest

import config
from career.files import FileProblem, join_lines, read_file, read_github_readme
from tests.conftest import SAMPLE_LINES


def test_word_file(sample_docx):
    assert read_file("cv.docx", sample_docx) == [" ".join(line.split()) for line in SAMPLE_LINES]


def test_pdf_file():
    pdf = pymupdf.open()
    pdf.new_page().insert_text((50, 50), ["Built a report", "in SQL."])
    assert read_file("cv.PDF", pdf.tobytes()) == ["Built a report", "in SQL."]


@pytest.mark.parametrize("name, content", [
    ("cv.exe", b"x"), ("cv", b"x"),
    ("cv.docx", b"not really a word file"), ("cv.pdf", b"not a pdf"),
    ("cv.txt", b"   \n "), ("cv.txt", b"\xff\xfe\x00bad"),
])
def test_bad_files_are_refused(name, content):
    with pytest.raises(FileProblem):
        read_file(name, content)


def test_large_files_are_refused_not_cut(monkeypatch):
    with pytest.raises(FileProblem):
        read_file("cv.txt", b"a" * (config.MAX_TEXT_CHARS + 1))
    monkeypatch.setattr(config, "MAX_FILE_MB", 0)
    with pytest.raises(FileProblem):
        read_file("cv.txt", b"a")


def test_broken_lines_are_joined():
    assert join_lines(["• Built real-", "time reports", "for stores."]) == "Built real-time reports for stores."


@pytest.mark.parametrize("link", ["http://github.com/a/b", "https://evil.com/a/b", "https://github.com/a", "file:///etc/passwd"])
def test_only_github_repo_links_are_fetched(link):
    with pytest.raises(FileProblem):
        read_github_readme(link)
