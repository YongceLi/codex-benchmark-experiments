from __future__ import annotations

import gzip
import io
import json
import re
import tarfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from .models import BenchmarkPaper, PaperRecord, SourceBundle


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def year_from_arxiv_id(arxiv_id: str) -> int | None:
    match = re.match(r"^(\d{2})(\d{2})\.\d{4,5}(?:v\d+)?$", arxiv_id)
    if not match:
        return None
    year = int(match.group(1))
    return 2000 + year


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned or "benchmark"


def _paper_urls(arxiv_id: str) -> tuple[str, str, str]:
    bare_id = arxiv_id.split("v", 1)[0]
    return (
        f"https://arxiv.org/abs/{bare_id}",
        f"https://arxiv.org/pdf/{bare_id}.pdf",
        f"https://arxiv.org/e-print/{bare_id}",
    )


def search_snapshot(snapshot_path: Path, benchmark_name: str, limit: int | None = None) -> list[PaperRecord]:
    needle = benchmark_name.lower()
    matches: list[PaperRecord] = []
    with snapshot_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if needle not in line.lower():
                continue
            payload = json.loads(line)
            arxiv_id = payload["id"]
            abs_url, pdf_url, source_url = _paper_urls(arxiv_id)
            matches.append(
                PaperRecord(
                    arxiv_id=arxiv_id,
                    title=collapse_whitespace(payload.get("title", "")),
                    abstract=collapse_whitespace(payload.get("abstract", "")),
                    categories=payload.get("categories", ""),
                    year=year_from_arxiv_id(arxiv_id),
                    abs_url=abs_url,
                    pdf_url=pdf_url,
                    source_url=source_url,
                    source="snapshot",
                )
            )
            if limit and len(matches) >= limit:
                break
    return matches


async def search_openalex(benchmark_name: str, client: httpx.AsyncClient, max_results: int, mailto: str) -> list[PaperRecord]:
    response = await client.get(
        "https://api.openalex.org/works",
        params={
            "search": benchmark_name,
            "per-page": max_results,
            "select": "display_name,abstract_inverted_index,publication_year,locations",
            "mailto": mailto,
        },
    )
    response.raise_for_status()
    payload = response.json()
    results: list[PaperRecord] = []
    for item in payload.get("results", []):
        arxiv_id = _openalex_arxiv_id(item)
        if not arxiv_id:
            continue
        abs_url, pdf_url, source_url = _paper_urls(arxiv_id)
        results.append(
            PaperRecord(
                arxiv_id=arxiv_id,
                title=collapse_whitespace(item.get("display_name") or ""),
                abstract=_decode_openalex_abstract(item.get("abstract_inverted_index") or {}),
                year=item.get("publication_year"),
                abs_url=abs_url,
                pdf_url=pdf_url,
                source_url=source_url,
                source="openalex",
            )
        )
    return results


def _decode_openalex_abstract(inverted_index: dict[str, list[int]]) -> str:
    if not inverted_index:
        return ""
    tokens: dict[int, str] = {}
    for token, positions in inverted_index.items():
        for position in positions:
            tokens[position] = token
    return " ".join(tokens[idx] for idx in range(max(tokens) + 1))


def _openalex_arxiv_id(item: dict[str, Any]) -> str | None:
    for location in item.get("locations") or []:
        landing = location.get("landing_page_url") or ""
        match = re.search(r"arxiv\.org/abs/([^/?#]+)", landing)
        if match:
            return match.group(1)
    return None


def choose_benchmark_paper(benchmark_name: str, matches: list[PaperRecord]) -> BenchmarkPaper:
    benchmark_norm = normalize_text(benchmark_name)
    scored: list[tuple[tuple[int, int, int], PaperRecord]] = []
    for paper in matches:
        title_norm = normalize_text(paper.title)
        exact_prefix = int(title_norm.startswith(benchmark_norm))
        title_contains = int(benchmark_norm in title_norm)
        benchmark_keywords = int(any(token in title_norm for token in ("benchmark", "dataset", "eval", "evaluation")))
        year = -(paper.year or 9999)
        scored.append(((exact_prefix * 100 + title_contains * 50 + benchmark_keywords * 10, year, -len(paper.title)), paper))
    _, winner = max(scored, key=lambda item: item[0])
    aliases = tuple(dict.fromkeys(filter(None, [benchmark_name, winner.title.split(":", 1)[0].strip()])))
    description = winner.abstract.split(". ", 1)[0].strip()
    return BenchmarkPaper(
        benchmark_name=benchmark_name,
        arxiv_id=winner.arxiv_id,
        title=winner.title,
        abstract=winner.abstract,
        description=description if description.endswith(".") else f"{description}.",
        year=winner.year,
        abs_url=winner.abs_url,
        pdf_url=winner.pdf_url,
        source_url=winner.source_url,
        aliases=aliases,
        original_title_normalized=normalize_text(winner.title),
    )


async def fetch_live_metadata(arxiv_id: str, client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.get(f"https://arxiv.org/abs/{quote(arxiv_id.split('v', 1)[0])}")
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    title = collapse_whitespace((soup.select_one("h1.title") or soup.select_one("h1")).get_text(" ", strip=True))
    title = re.sub(r"^Title:\s*", "", title)
    abstract = collapse_whitespace((soup.select_one("blockquote.abstract") or soup.select_one("blockquote")).get_text(" ", strip=True))
    abstract = re.sub(r"^Abstract:\s*", "", abstract)
    return {"title": title, "abstract": abstract}


async def download_source_bundle(arxiv_id: str, client: httpx.AsyncClient, cache_dir: Path) -> SourceBundle | None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{arxiv_id.replace('/', '_')}.bin"
    raw_bytes: bytes
    if cache_path.exists():
        raw_bytes = cache_path.read_bytes()
    else:
        response = await client.get(f"https://arxiv.org/e-print/{quote(arxiv_id.split('v', 1)[0])}")
        if response.status_code != 200:
            return None
        raw_bytes = response.content
        cache_path.write_bytes(raw_bytes)

    files = _read_source_files(raw_bytes, arxiv_id)
    if not files:
        return None
    combined_text = "\n".join(files.values())
    macros = extract_simple_macros(files)
    return SourceBundle(arxiv_id=arxiv_id, files=files, macros=macros, combined_text=combined_text)


def _read_source_files(raw_bytes: bytes, arxiv_id: str) -> dict[str, str]:
    try:
        with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:gz") as archive:
            return _extract_archive_text_files(archive)
    except tarfile.ReadError:
        pass

    try:
        text = gzip.decompress(raw_bytes).decode("utf-8", errors="ignore")
    except OSError:
        return {}
    return {f"{arxiv_id}.tex": text}


def _extract_archive_text_files(archive: tarfile.TarFile) -> dict[str, str]:
    files: dict[str, str] = {}
    for member in archive.getmembers():
        if not member.isfile():
            continue
        if member.size > 8_000_000:
            continue
        suffix = Path(member.name).suffix.lower()
        if suffix and suffix not in {".tex", ".bib", ".bbl", ".sty", ".cls", ".txt"}:
            continue
        extracted = archive.extractfile(member)
        if extracted is None:
            continue
        raw = extracted.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = raw.decode("latin-1")
            except UnicodeDecodeError:
                continue
        files[member.name] = text
    return files


def extract_simple_macros(files: dict[str, str]) -> dict[str, str]:
    macros: dict[str, str] = {}
    for text in files.values():
        for command in ("newcommand", "renewcommand", "providecommand"):
            macros.update(_parse_newcommand_like(text, command))
        macros.update(_parse_def_commands(text))
    return macros


def _parse_newcommand_like(text: str, command: str) -> dict[str, str]:
    prefix = f"\\{command}"
    found: dict[str, str] = {}
    start = 0
    while True:
        idx = text.find(prefix, start)
        if idx == -1:
            break
        pos = idx + len(prefix)
        while pos < len(text) and text[pos] in "* \t\r\n":
            pos += 1
        if pos >= len(text) or text[pos] != "{":
            start = idx + 1
            continue
        name, pos = _read_braced(text, pos)
        if not name.startswith("\\"):
            start = idx + 1
            continue
        while pos < len(text) and text[pos].isspace():
            pos += 1
        arg_count = None
        if pos < len(text) and text[pos] == "[":
            _, pos = _read_bracketed(text, pos)
            arg_count = True
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos < len(text) and text[pos] == "[":
            _, pos = _read_bracketed(text, pos)
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text) or text[pos] != "{":
            start = idx + 1
            continue
        body, pos = _read_braced(text, pos)
        if not arg_count:
            found[name[1:]] = body
        start = pos
    return found


def _parse_def_commands(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    pattern = re.compile(r"\\def\\([A-Za-z@]+)\s*")
    for match in pattern.finditer(text):
        pos = match.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        body, _ = _read_braced(text, pos)
        found[match.group(1)] = body
    return found


def _read_braced(text: str, start: int) -> tuple[str, int]:
    depth = 0
    pos = start
    chars: list[str] = []
    while pos < len(text):
        char = text[pos]
        if char == "{":
            depth += 1
            if depth > 1:
                chars.append(char)
        elif char == "}":
            depth -= 1
            if depth == 0:
                return ("".join(chars), pos + 1)
            chars.append(char)
        else:
            chars.append(char)
        pos += 1
    return ("".join(chars), pos)


def _read_bracketed(text: str, start: int) -> tuple[str, int]:
    depth = 0
    pos = start
    chars: list[str] = []
    while pos < len(text):
        char = text[pos]
        if char == "[":
            depth += 1
            if depth > 1:
                chars.append(char)
        elif char == "]":
            depth -= 1
            if depth == 0:
                return ("".join(chars), pos + 1)
            chars.append(char)
        else:
            chars.append(char)
        pos += 1
    return ("".join(chars), pos)
