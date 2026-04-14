from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import httpx
import fitz

from benchmark_leaderboard.models import Paper
from benchmark_leaderboard.rate_limit import AsyncRateLimiter

ARXIV_API = "http://export.arxiv.org/api/query"
SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1"
ARXIV_NS = {"atom": "http://www.w3.org/2005/Atom"}


class BenchmarkCorpus:
    async def search_benchmark_candidates(self, benchmark_name: str) -> list[Paper]:
        raise NotImplementedError

    async def get_citations(self, paper: Paper, *, limit: int) -> list[Paper]:
        raise NotImplementedError

    async def get_paper_text(self, paper: Paper) -> str:
        raise NotImplementedError

    async def close(self) -> None:
        return None


@dataclass(slots=True)
class FixtureBenchmarkCorpus(BenchmarkCorpus):
    fixture_dir: Path

    async def search_benchmark_candidates(self, benchmark_name: str) -> list[Paper]:
        return [Paper.model_validate(item) for item in self._read_json("benchmark_candidates.json")]

    async def get_citations(self, paper: Paper, *, limit: int) -> list[Paper]:
        return [Paper.model_validate(item) for item in self._read_json("citations.json")[:limit]]

    async def get_paper_text(self, paper: Paper) -> str:
        path = self.fixture_dir / "papers" / f"{paper.paper_id}.txt"
        return path.read_text()

    def _read_json(self, name: str) -> list[dict]:
        return json.loads((self.fixture_dir / name).read_text())


@dataclass(slots=True)
class LiveBenchmarkCorpus(BenchmarkCorpus):
    client: httpx.AsyncClient
    rate_limiter: AsyncRateLimiter

    async def search_benchmark_candidates(self, benchmark_name: str) -> list[Paper]:
        params = {
            "search_query": f'all:"{benchmark_name}"',
            "start": 0,
            "max_results": 10,
        }
        await self.rate_limiter.acquire()
        response = await self.client.get(ARXIV_API, params=params)
        response.raise_for_status()
        return self._parse_arxiv_feed(response.text)

    async def get_citations(self, paper: Paper, *, limit: int) -> list[Paper]:
        identifier = f"ARXIV:{paper.arxiv_id}" if paper.arxiv_id else paper.paper_id
        fields = ",".join(
            [
                "title",
                "abstract",
                "year",
                "url",
                "venue",
                "citationCount",
                "externalIds",
                "openAccessPdf",
            ]
        )
        citations: list[Paper] = []
        offset = 0
        while len(citations) < limit:
            await self.rate_limiter.acquire()
            response = await self.client.get(
                f"{SEMANTIC_SCHOLAR_API}/paper/{identifier}/citations",
                params={"fields": f"citingPaper.{fields}", "limit": min(100, limit - len(citations)), "offset": offset},
            )
            response.raise_for_status()
            payload = response.json()
            items = payload.get("data", [])
            if not items:
                break
            for item in items:
                citing = item.get("citingPaper") or {}
                citations.append(self._semantic_paper(citing))
            offset += len(items)
        return citations

    async def get_paper_text(self, paper: Paper) -> str:
        if not paper.pdf_url and paper.arxiv_id:
            paper = paper.model_copy(update={"pdf_url": f"https://arxiv.org/pdf/{paper.arxiv_id}.pdf"})
        if not paper.pdf_url:
            return paper.abstract or ""
        await self.rate_limiter.acquire()
        response = await self.client.get(paper.pdf_url)
        response.raise_for_status()
        document = fitz.open(stream=response.content, filetype="pdf")
        pages = [page.get_text("text") for page in document]
        text = "\n".join(pages).strip()
        return text or (paper.abstract or "")

    async def close(self) -> None:
        await self.client.aclose()

    def _parse_arxiv_feed(self, xml_text: str) -> list[Paper]:
        root = ET.fromstring(xml_text)
        papers: list[Paper] = []
        for entry in root.findall("atom:entry", ARXIV_NS):
            entry_id = entry.findtext("atom:id", default="", namespaces=ARXIV_NS)
            arxiv_id = entry_id.rsplit("/", maxsplit=1)[-1]
            title = (entry.findtext("atom:title", default="", namespaces=ARXIV_NS) or "").strip().replace("\n", " ")
            abstract = (entry.findtext("atom:summary", default="", namespaces=ARXIV_NS) or "").strip()
            published = entry.findtext("atom:published", default="", namespaces=ARXIV_NS)
            year = int(published[:4]) if published else None
            papers.append(
                Paper(
                    paper_id=arxiv_id,
                    arxiv_id=arxiv_id,
                    title=title,
                    abstract=abstract,
                    year=year,
                    url=f"https://arxiv.org/abs/{arxiv_id}",
                    pdf_url=f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                )
            )
        return papers

    def _semantic_paper(self, payload: dict) -> Paper:
        external_ids = payload.get("externalIds") or {}
        open_access_pdf = payload.get("openAccessPdf") or {}
        arxiv_id = external_ids.get("ArXiv")
        doi = external_ids.get("DOI")
        paper_id = payload.get("paperId") or arxiv_id or payload.get("title", "unknown")
        return Paper(
            paper_id=paper_id,
            title=payload.get("title", ""),
            abstract=payload.get("abstract"),
            year=payload.get("year"),
            arxiv_id=arxiv_id,
            doi=doi,
            url=payload.get("url") or (f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else None),
            pdf_url=open_access_pdf.get("url") or (f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else None),
            citation_count=payload.get("citationCount"),
            venue=payload.get("venue"),
        )
