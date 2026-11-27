"""Exercise A: Compare chunking strategies on the 30 Kubernetes Markdown docs."""

from __future__ import annotations

from tabulate import tabulate

from .chunking import (
    ChunkRecord,
    chunk_fixed_size,
    chunk_markdown_aware,
    chunk_recursive,
    chunk_semantic,
    compute_stats,
)
from .corpus import load_corpus


def _preview(text: str, limit: int = 180) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "..."


def _find_boundary_examples(
    chunks_by_strategy: dict[str, list[ChunkRecord]],
) -> dict[str, dict[str, str]]:
    """Extract real good and poor boundary examples from the deployment.md chunks."""
    examples: dict[str, dict[str, str]] = {}
    target_doc = "concepts/workloads/controllers/deployment.md"

    for name, chunks in chunks_by_strategy.items():
        doc_chunks = [c for c in chunks if c.doc_id == target_doc]
        poor = None
        good = None
        for c in doc_chunks:
            # Poor boundary: starts mid-word/lowercase or ends mid-code/mid-heading
            if poor is None and (
                (c.text and c.text[0].islower())
                or c.text.rstrip().endswith("#")
                or c.text.count("```") % 2 == 1
            ):
                poor = f"seq={c.seq_num} ({c.char_count} chars): {_preview(c.text, 200)}"
            if good is None and (
                c.seq_num > 1
                and (c.text.lstrip().startswith("#") or c.text.lstrip().startswith("["))
                and c.text.count("```") % 2 == 0
                and 250 <= c.char_count <= 1200
            ):
                good = f"seq={c.seq_num} [{c.heading_path}] ({c.char_count} chars): {_preview(c.text, 200)}"
        examples[name] = {
            "good": good or f"seq={doc_chunks[0].seq_num}: {_preview(doc_chunks[0].text, 200)}",
            "poor": poor or "None observed in deployment.md (clean section/sentence alignment)",
        }
    return examples


def run_comparison() -> None:
    docs = load_corpus()
    print(f"Loaded {len(docs)} Kubernetes Markdown documents.\n")

    fixed = chunk_fixed_size(docs, chunk_size=1000, chunk_overlap=150)
    recursive = chunk_recursive(docs, chunk_size=1000, chunk_overlap=150)
    md_aware = chunk_markdown_aware(docs, chunk_size=1000, chunk_overlap=150)
    semantic = chunk_semantic(docs, breakpoint_percentile=20.0, max_chunk_chars=1500)

    stats = [
        compute_stats("fixed_size", fixed, 150, "No (arbitrary char cutoffs)"),
        compute_stats("recursive", recursive, 150, "Partial (splits on headings when possible, no hierarchy breadcrumb)"),
        compute_stats("markdown_aware", md_aware, 150, "Yes (full heading hierarchy preserved in metadata & sub-chunks)"),
        compute_stats("semantic", semantic, 0, "Partial (groups adjacent topical sentences; may merge/split headers)"),
    ]

    rows = [
        [
            s.strategy,
            s.total_chunks,
            s.avg_chars,
            s.min_chars,
            s.max_chars,
            s.overlap_chars,
            s.headings_split_midline,
            s.heading_preservation,
        ]
        for s in stats
    ]
    print(
        tabulate(
            rows,
            headers=[
                "Strategy",
                "Total Chunks",
                "Avg Chars",
                "Min Chars",
                "Max Chars",
                "Overlap",
                "Lowercase Starts",
                "Heading Preservation",
            ],
            tablefmt="github",
        )
    )

    print("\n--- Boundary Examples (from deployment.md) ---")
    examples = _find_boundary_examples(
        {
            "fixed_size": fixed,
            "recursive": recursive,
            "markdown_aware": md_aware,
            "semantic": semantic,
        }
    )
    for strat, ex in examples.items():
        print(f"\n[{strat}]")
        print(f"  Good: {ex['good']}")
        print(f"  Poor: {ex['poor']}")


if __name__ == "__main__":
    run_comparison()
