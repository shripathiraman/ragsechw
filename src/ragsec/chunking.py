"""Four chunking strategies and quantitative/qualitative comparison."""

from __future__ import annotations

from dataclasses import dataclass
import re
from statistics import mean
import numpy as np
from langchain_text_splitters import (
    CharacterTextSplitter,
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from .corpus import SourceDocument
from .embeddings import embed_passages


@dataclass(frozen=True)
class ChunkRecord:
    doc_id: str
    strategy: str
    seq_num: int
    heading_path: str
    text: str
    char_count: int


@dataclass(frozen=True)
class StrategyStats:
    strategy: str
    overlap_chars: int
    heading_preservation: str
    total_chunks: int
    avg_chars: float
    min_chars: int
    max_chars: int
    headings_split_midline: int


_HEADING_LINE_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_CODE_FENCE_RE = re.compile(r"(```[\s\S]*?```)", re.MULTILINE)


def _infer_heading_from_text(text: str, doc_title: str) -> str:
    for line in text.splitlines():
        m = _HEADING_LINE_RE.match(line.strip())
        if m:
            return m.group(2).strip()
    return doc_title


def chunk_fixed_size(
    docs: list[SourceDocument], chunk_size: int = 1000, chunk_overlap: int = 150
) -> list[ChunkRecord]:
    splitter = CharacterTextSplitter(
        separator="",
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        is_separator_regex=False,
    )
    chunks: list[ChunkRecord] = []
    for doc in docs:
        pieces = splitter.split_text(doc.clean_markdown)
        for idx, piece in enumerate(pieces, start=1):
            chunks.append(
                ChunkRecord(
                    doc_id=doc.doc_id,
                    strategy="fixed_size",
                    seq_num=idx,
                    heading_path=_infer_heading_from_text(piece, doc.title),
                    text=piece,
                    char_count=len(piece),
                )
            )
    return chunks


def chunk_recursive(
    docs: list[SourceDocument], chunk_size: int = 1000, chunk_overlap: int = 150
) -> list[ChunkRecord]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n## ", "\n### ", "\n#### ", "\n\n", "\n", ". ", " ", ""],
    )
    chunks: list[ChunkRecord] = []
    for doc in docs:
        pieces = splitter.split_text(doc.clean_markdown)
        for idx, piece in enumerate(pieces, start=1):
            chunks.append(
                ChunkRecord(
                    doc_id=doc.doc_id,
                    strategy="recursive",
                    seq_num=idx,
                    heading_path=_infer_heading_from_text(piece, doc.title),
                    text=piece,
                    char_count=len(piece),
                )
            )
    return chunks


def chunk_markdown_aware(
    docs: list[SourceDocument], chunk_size: int = 1000, chunk_overlap: int = 150
) -> list[ChunkRecord]:
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[
            ("#", "h1"),
            ("##", "h2"),
            ("###", "h3"),
            ("####", "h4"),
        ],
        strip_headers=False,
    )
    sub_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks: list[ChunkRecord] = []
    for doc in docs:
        sections = header_splitter.split_text(doc.clean_markdown)
        seq = 1
        for sec in sections:
            headers = [
                sec.metadata[k]
                for k in ("h1", "h2", "h3", "h4")
                if k in sec.metadata and sec.metadata[k]
            ]
            heading_path = " > ".join(headers) if headers else doc.title
            content = sec.page_content.strip()
            if not content:
                continue
            if len(content) <= chunk_size:
                pieces = [content]
            else:
                pieces = sub_splitter.split_text(content)
            for piece in pieces:
                piece = piece.strip()
                if not piece:
                    continue
                # Preserve section breadcrumb inside chunk text when a sub-split drops the heading
                if not piece.lstrip().startswith("#") and heading_path:
                    enriched = f"[{heading_path}]\n{piece}"
                else:
                    enriched = piece
                chunks.append(
                    ChunkRecord(
                        doc_id=doc.doc_id,
                        strategy="markdown_aware",
                        seq_num=seq,
                        heading_path=heading_path,
                        text=enriched,
                        char_count=len(enriched),
                    )
                )
                seq += 1
    return chunks


def _split_semantic_units(markdown_text: str) -> list[str]:
    """Split prose into sentences while keeping fenced code blocks intact."""
    units: list[str] = []
    parts = _CODE_FENCE_RE.split(markdown_text)
    for part in parts:
        if not part.strip():
            continue
        if part.startswith("```"):
            units.append(part.strip())
            continue
        for para in part.split("\n\n"):
            para = para.strip()
            if not para:
                continue
            if _HEADING_LINE_RE.match(para):
                units.append(para)
                continue
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9`\[])", para)
            for sent in sentences:
                sent = sent.strip()
                if sent:
                    units.append(sent)
    return units


def chunk_semantic(
    docs: list[SourceDocument],
    breakpoint_percentile: float = 20.0,
    max_chunk_chars: int = 1500,
    min_chunk_chars: int = 200,
) -> list[ChunkRecord]:
    """Group adjacent sentences/blocks by embedding cosine similarity drops."""
    chunks: list[ChunkRecord] = []
    for doc in docs:
        units = _split_semantic_units(doc.clean_markdown)
        if not units:
            continue
        if len(units) == 1:
            chunks.append(
                ChunkRecord(
                    doc_id=doc.doc_id,
                    strategy="semantic",
                    seq_num=1,
                    heading_path=_infer_heading_from_text(units[0], doc.title),
                    text=units[0],
                    char_count=len(units[0]),
                )
            )
            continue

        # Sliding window context (unit + neighbors) reduces noisy sentence-level jumps
        windows = []
        for i in range(len(units)):
            lo = max(0, i - 1)
            hi = min(len(units), i + 2)
            windows.append(" ".join(units[lo:hi]))
        embs = embed_passages(windows, batch_size=64)
        # Adjacent cosine similarities (embeddings are L2-normalized)
        sims = [float(np.dot(embs[i], embs[i + 1])) for i in range(len(units) - 1)]
        threshold = float(np.percentile(sims, breakpoint_percentile)) if sims else 0.0

        grouped: list[str] = []
        buf: list[str] = [units[0]]
        buf_len = len(units[0])
        for i, sim in enumerate(sims):
            nxt = units[i + 1]
            should_split = (sim < threshold and buf_len >= min_chunk_chars) or (
                buf_len + 2 + len(nxt) > max_chunk_chars and buf_len >= min_chunk_chars
            )
            if should_split:
                grouped.append("\n\n".join(buf))
                buf = [nxt]
                buf_len = len(nxt)
            else:
                buf.append(nxt)
                buf_len += 2 + len(nxt)
        if buf:
            grouped.append("\n\n".join(buf))

        current_heading = doc.title
        for idx, piece in enumerate(grouped, start=1):
            inferred = _infer_heading_from_text(piece, current_heading)
            if inferred != current_heading:
                current_heading = inferred
            chunks.append(
                ChunkRecord(
                    doc_id=doc.doc_id,
                    strategy="semantic",
                    seq_num=idx,
                    heading_path=current_heading,
                    text=piece,
                    char_count=len(piece),
                )
            )
    return chunks


def compute_stats(
    strategy: str,
    chunks: list[ChunkRecord],
    overlap_chars: int,
    heading_preservation: str,
) -> StrategyStats:
    sizes = [c.char_count for c in chunks]
    # Heuristic check: chunk starts mid-word or ends mid-heading ("#..." without body)
    broken_starts = sum(
        1
        for c in chunks
        if c.text and c.text[0].islower()
    )
    return StrategyStats(
        strategy=strategy,
        overlap_chars=overlap_chars,
        heading_preservation=heading_preservation,
        total_chunks=len(chunks),
        avg_chars=round(mean(sizes), 1) if sizes else 0.0,
        min_chars=min(sizes) if sizes else 0,
        max_chars=max(sizes) if sizes else 0,
        headings_split_midline=broken_starts,
    )
