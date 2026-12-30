"""Reads a regulation from a PDF (M08-02): articles with their page, and the duties in them.

No AI has a part in it. An article starts at a heading such as "Article 7", "Section 2.1", "4.2.1
Title" or the Arabic heading; a duty is a sentence with a word such as "shall" or "must". What it
finds is a proposal: a person confirms or rejects each article. The file comes from outside, so it
is read in a process of its own, with a limit on time and memory.
"""

import io
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import asdict, dataclass

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 400
MAX_CLAUSES = 1000
MAX_TEXT = 8000  # characters of one article
SECONDS = 30
MEMORY = 1024 * 1024 * 1024

WORDS = (
    r"Article|Art\.|Section|Clause|Regulation|Rule|Requirement"
    r"|\u0627\u0644\u0645\u0627\u062f\u0629|\u0645\u0627\u062f\u0629"  # "the article", "article"
)
HEADING = re.compile(
    rf"^\s*(?P<word>{WORDS})\s*\(?(?P<number>[0-9\u0660-\u0669]+(?:\.[0-9\u0660-\u0669]+)*)\)?"
    r"(?P<rest>(?:[\s:.\-\u2013\u2014].*)?)$",
    re.IGNORECASE,
)
# A PDF often stores an Arabic line with the number in front of the word.
ARABIC = re.compile(
    r"^\s*[()]*(?P<number>[0-9\u0660-\u0669]+)[()]*\s*"
    r"(?P<word>\u0627\u0644\u0645\u0627\u062f\u0629|\u0645\u0627\u062f\u0629)(?P<rest>(?:[\s:].*)?)$"
)
NUMBERED = re.compile(r"^\s*(?P<number>\d{1,3}(?:\.\d{1,3}){1,4})\.?\s+(?P<rest>\S.*)$")
MUST_NOT = re.compile(
    r"\b(?:shall|must|may|should)\s+not\b|\bprohibited\b|\bforbidden\b"
    r"|\u064a\u062d\u0638\u0631|\u0644\u0627 \u064a\u062c\u0648\u0632",
    re.IGNORECASE,
)
MUST = re.compile(
    r"\b(?:shall|must|is required to|are required to|is obliged to|are obliged to)\b"
    r"|\u064a\u062c\u0628|\u064a\u0644\u062a\u0632\u0645|\u062a\u0644\u062a\u0632\u0645",
    re.IGNORECASE,
)
SENTENCE = re.compile(r"(?<=[.;:\u061b])\s+(?=[A-Z(\u0600-\u06ff\d])")


class Unreadable(ValueError):
    """Why nothing could be read, in words for the person who sent the file."""


@dataclass
class Duty:
    kind: str  # must or must_not
    text: str


@dataclass
class Clause:
    ref: str
    page: int
    text: str
    duties: list[Duty]


def duties_of(text: str) -> list[Duty]:
    found = []
    for sentence in SENTENCE.split(" ".join(text.split())):
        kind = (
            "must_not" if MUST_NOT.search(sentence) else "must" if MUST.search(sentence) else None
        )
        if kind:
            found.append(Duty(kind, sentence.strip()[:1000]))
    return found


def clauses_of(pages: list[str]) -> list[Clause]:
    """Text before the first heading is left out. A heading that comes twice, as in a table of
    contents, keeps its longer text."""
    word = any(
        HEADING.match(line) or ARABIC.match(line) for text in pages for line in text.splitlines()
    )
    found: dict[str, tuple[int, list[str]]] = {}
    current: tuple[str, int, list[str]] | None = None

    def keep() -> None:
        if current is None:
            return
        ref, page, lines = current
        old = found.get(ref)
        if old is None or len("\n".join(old[1])) < len("\n".join(lines)):
            found.pop(ref, None)
            found[ref] = (page, lines)

    for number, text in enumerate(pages, start=1):
        for line in text.splitlines():
            match = HEADING.match(line) or ARABIC.match(line) if word else NUMBERED.match(line)
            if match:
                keep()
                name = match.groupdict().get("word")
                ref = f"{name.rstrip('.').capitalize()} " if name else ""
                current = (ref + match["number"], number, [match["rest"].strip(" :.-\u2013\u2014")])
            elif current is not None:
                current[2].append(line)
    keep()
    clauses = []
    for ref, (page, lines) in sorted(found.items(), key=lambda item: item[1][0]):
        body = "\n".join(line.strip() for line in lines if line.strip())[:MAX_TEXT]
        if body:
            clauses.append(Clause(ref[:64], page, body, duties_of(body)))
    return clauses[:MAX_CLAUSES]


def _read(content: bytes) -> dict:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise Unreadable("The PDF is protected by a password.")
        if len(reader.pages) > MAX_PAGES:
            raise Unreadable(f"The PDF has more than {MAX_PAGES} pages.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PyPdfError, KeyError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        if isinstance(exc, Unreadable):
            raise
        raise Unreadable("The file is not a readable PDF.") from exc
    # NFKC also turns the joined letter shapes of an Arabic PDF back into plain letters.
    pages = [unicodedata.normalize("NFKC", text.replace("\x00", "")) for text in pages]
    if not any(text.strip() for text in pages):
        raise Unreadable("The PDF holds no text. It is probably a scan, which ICD cannot read.")
    clauses = clauses_of(pages)
    if not clauses:
        raise Unreadable(
            "No articles were found. ICD looks for lines that begin with Article 1, Section 1, "
            "Clause 1 or a number such as 4.2."
        )
    return {"pages": len(pages), "clauses": [asdict(c) for c in clauses]}


def read_regulation(content: bytes) -> dict:
    """{"pages": n, "clauses": [...]}, or Unreadable with the reason."""
    if len(content) > MAX_BYTES:
        raise Unreadable(f"The PDF is larger than {MAX_BYTES // 1024 // 1024} MB.")
    if not content.lstrip()[:5] == b"%PDF-":
        raise Unreadable("The file is not a PDF.")
    try:
        done = subprocess.run(
            [sys.executable, "-m", "app.grc.pdf"], input=content, capture_output=True,
            timeout=SECONDS, check=False,
        )  # fmt: skip
        answer = json.loads(done.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        raise Unreadable("The PDF could not be read within the limits of time and memory.") from exc
    if "problem" in answer:
        raise Unreadable(answer["problem"])
    return answer


def main() -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
    except (ImportError, ValueError):  # Windows has no such limits; the time limit stays
        pass
    try:
        answer = _read(sys.stdin.buffer.read())
    except Unreadable as exc:
        answer = {"problem": str(exc)}
    sys.stdout.write(json.dumps(answer))


if __name__ == "__main__":
    main()
