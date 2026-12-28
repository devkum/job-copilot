"""
career/files.py: turns an uploaded file, or a GitHub link, into plain lines of text.
"""

import hashlib
import io
import re
import urllib.error
import urllib.request
from pathlib import Path

import docx
import pymupdf

import config


class FileProblem(Exception):
    """The file can't be used. The message is written for the person using the app."""


def read_file(name: str, content: bytes) -> list[str]:
    """Check an uploaded file and return its text, one item per line, without blank lines."""
    kind = Path(name).suffix.lower().lstrip(".")
    if kind not in config.ALLOWED_FILE_TYPES:
        raise FileProblem(f"This app reads {', '.join(config.ALLOWED_FILE_TYPES)} files, not .{kind or 'unknown'}.")
    if len(content) > config.MAX_FILE_MB * 1024 * 1024:
        raise FileProblem(f"The file is larger than {config.MAX_FILE_MB} MB.")
    try:
        if kind == "docx":
            lines = _docx_lines(content)
        elif kind == "pdf":
            lines = _pdf_lines(content)
        else:
            lines = content.decode("utf-8-sig").splitlines()
    except Exception:
        # A renamed or damaged file fails inside the reading library in many different ways.
        raise FileProblem(f"This file could not be opened as .{kind}. It may be damaged, password protected or renamed.")

    lines = [" ".join(line.split()) for line in lines]
    lines = [line for line in lines if line]
    if not lines:
        raise FileProblem("No text was found. If this is a scanned PDF (a picture of a page), use the Word version.")
    check_length("\n".join(lines))
    return lines


def check_length(text: str) -> None:
    if len(text) > config.MAX_TEXT_CHARS:
        raise FileProblem(f"This has {len(text):,} characters and the limit is {config.MAX_TEXT_CHARS:,}. "
                          "Use a shorter version or the relevant part only.")


def _docx_lines(content: bytes) -> list[str]:
    lines = []

    def walk(container):
        # Paragraphs and tables in the order they appear on the page.
        for block in container.iter_inner_content():
            if hasattr(block, "rows"):
                seen = set()
                for row in block.rows:
                    for cell in row.cells:
                        if cell._tc not in seen:      # merged cells show up more than once
                            seen.add(cell._tc)
                            walk(cell)
            else:
                lines.extend(block.text.replace("\t", "   ").splitlines())

    walk(docx.Document(io.BytesIO(content)))
    return lines


def _pdf_lines(content: bytes) -> list[str]:
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        return [line for page in pdf for line in page.get_text().splitlines()]


BULLET_MARK = re.compile(r"^\s*[•●▪◦‣·\-–*]\s+")


def join_lines(lines: list[str]) -> str:
    """Put a bullet that was broken over several lines back together, without its bullet mark."""
    text = ""
    for line in lines:
        line = BULLET_MARK.sub("", line).strip()
        # "real-" + "time" joins without a space; everything else gets one.
        text += line if not text or text.endswith("-") else f" {line}"
    return text


def fingerprint(text: str) -> str:
    """The same text always gives the same code, which is how a repeat upload is spotted."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


GITHUB_LINK = re.compile(r"^https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?/?$")


def read_github_readme(link: str) -> str:
    """Fetch the README of a public GitHub repo."""
    match = GITHUB_LINK.match(link.strip())
    if not match:
        raise FileProblem("Use a link to a repo's main page, like https://github.com/name/project")
    owner, repo = match.groups()
    request = urllib.request.Request(
        f"https://api.github.com/repos/{owner}/{repo}/readme",
        headers={"Accept": "application/vnd.github.raw+json", "User-Agent": "job-copilot"})
    try:
        with urllib.request.urlopen(request, timeout=15) as reply:
            text = reply.read(config.MAX_FILE_MB * 1024 * 1024).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FileProblem("No README found. The repo may be private or misspelled. You can paste the text instead.")
        raise FileProblem(f"GitHub returned an error ({error.code}). You can paste the README text instead.")
    except OSError:
        raise FileProblem("Could not reach GitHub. Check your internet connection, or paste the README text.")
    check_length(text)
    return text
