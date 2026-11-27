"""PostgreSQL + pgvector ingestion, RLS-enforced retrieval, and membership admin."""

from __future__ import annotations

from dataclasses import dataclass
import psycopg
from pgvector.psycopg import register_vector

from .chunking import ChunkRecord
from .config import load_db_config
from .corpus import SourceDocument
from .embeddings import embed_passages, embed_query


@dataclass(frozen=True)
class RetrievalHit:
    chunk_id: int
    doc_id: str
    title: str
    source_url: str
    source_path: str
    knowledge_area: str
    access_classification: str
    allowed_groups: list[str]
    seq_num: int
    heading_path: str
    cosine_distance: float
    chunk_text: str


def ingest_documents_and_chunks(
    docs: list[SourceDocument],
    chunks: list[ChunkRecord],
    strategy: str = "markdown_aware",
) -> tuple[int, int]:
    """Upsert documents, permissions, embeddings, and chunks as rag_ingestor."""
    cfg = load_db_config()
    texts = [c.text for c in chunks]
    vectors = embed_passages(texts, batch_size=32)

    with psycopg.connect(cfg.ingest_dsn()) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            # Clear prior chunks for this strategy so re-ingestion stays idempotent
            cur.execute("DELETE FROM chunks WHERE chunk_strategy = %s;", (strategy,))

            for doc in docs:
                cur.execute(
                    """
                    INSERT INTO documents (
                        doc_id, filename, title, source_path, source_url,
                        knowledge_area, access_classification
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (doc_id) DO UPDATE SET
                        filename = EXCLUDED.filename,
                        title = EXCLUDED.title,
                        source_path = EXCLUDED.source_path,
                        source_url = EXCLUDED.source_url,
                        knowledge_area = EXCLUDED.knowledge_area,
                        access_classification = EXCLUDED.access_classification;
                    """,
                    (
                        doc.doc_id,
                        doc.filename,
                        doc.title,
                        doc.source_path,
                        doc.source_url,
                        doc.knowledge_area,
                        doc.access_classification,
                    ),
                )
                cur.execute("DELETE FROM document_permissions WHERE doc_id = %s;", (doc.doc_id,))
                for grp in doc.allowed_groups:
                    cur.execute(
                        """
                        INSERT INTO document_permissions (doc_id, group_name)
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING;
                        """,
                        (doc.doc_id, grp),
                    )

            for chunk, vec in zip(chunks, vectors, strict=True):
                cur.execute(
                    """
                    INSERT INTO chunks (
                        doc_id, chunk_strategy, seq_num, heading_path,
                        chunk_text, char_count, embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s);
                    """,
                    (
                        chunk.doc_id,
                        chunk.strategy,
                        chunk.seq_num,
                        chunk.heading_path,
                        chunk.text,
                        chunk.char_count,
                        vec.tolist(),
                    ),
                )
        conn.commit()
    return len(docs), len(chunks)


def retrieve_for_user(
    username: str,
    query: str,
    top_k: int = 5,
    strategy: str = "markdown_aware",
    doc_filter: str | None = None,
) -> list[RetrievalHit]:
    """
    Execute cosine-distance retrieval using the least-privilege rag_reader role.
    PostgreSQL RLS enforces authorization inside the database before any row is returned.
    """
    cfg = load_db_config()
    qvec = embed_query(query)

    with psycopg.connect(cfg.reader_dsn()) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            # Transaction-scoped identity binding (reset automatically on commit/rollback)
            cur.execute("SELECT set_config('app.current_user_id', %s, true);", (username,))

            sql = """
                SELECT
                    c.chunk_id,
                    d.doc_id,
                    d.title,
                    d.source_url,
                    d.source_path,
                    d.knowledge_area,
                    d.access_classification,
                    COALESCE(
                        (SELECT array_agg(dp.group_name ORDER BY dp.group_name)
                         FROM document_permissions dp
                         WHERE dp.doc_id = d.doc_id),
                        ARRAY[]::TEXT[]
                    ) AS allowed_groups,
                    c.seq_num,
                    c.heading_path,
                    (c.embedding <=> %s::vector) AS cosine_distance,
                    c.chunk_text
                FROM chunks c
                JOIN documents d ON d.doc_id = c.doc_id
                WHERE c.chunk_strategy = %s
            """
            params: list[object] = [qvec, strategy]
            if doc_filter:
                sql += " AND d.doc_id = %s"
                params.append(doc_filter)
            sql += " ORDER BY c.embedding <=> %s::vector ASC LIMIT %s;"
            params.extend([qvec, top_k])

            cur.execute(sql, params)
            rows = cur.fetchall()

    return [
        RetrievalHit(
            chunk_id=row[0],
            doc_id=row[1],
            title=row[2],
            source_url=row[3],
            source_path=row[4],
            knowledge_area=row[5],
            access_classification=row[6],
            allowed_groups=list(row[7]),
            seq_num=row[8],
            heading_path=row[9],
            cosine_distance=round(float(row[10]), 4),
            chunk_text=row[11],
        )
        for row in rows
    ]


def count_visible_rows_for_user(username: str) -> tuple[int, int]:
    """Verify RLS enforcement directly on documents and chunks tables."""
    cfg = load_db_config()
    with psycopg.connect(cfg.reader_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('app.current_user_id', %s, true);", (username,))
            cur.execute("SELECT COUNT(*) FROM documents;")
            doc_count = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM chunks;")
            chunk_count = int(cur.fetchone()[0])
    return doc_count, chunk_count


def get_user_groups(username: str) -> list[str]:
    cfg = load_db_config()
    with psycopg.connect(cfg.reader_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT group_name FROM user_groups WHERE username = %s ORDER BY group_name;",
                (username,),
            )
            return [r[0] for r in cur.fetchall()]


def revoke_user_group(username: str, group_name: str) -> int:
    cfg = load_db_config()
    with psycopg.connect(cfg.ingest_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM user_groups WHERE username = %s AND group_name = %s;",
                (username, group_name),
            )
            deleted = cur.rowcount
        conn.commit()
    return deleted


def grant_user_group(username: str, group_name: str) -> None:
    cfg = load_db_config()
    with psycopg.connect(cfg.ingest_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_groups (username, group_name)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING;
                """,
                (username, group_name),
            )
        conn.commit()
