"""Configuration loader for database roles and embedding model."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data" / "k8s_docs" / "content" / "en" / "docs"
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class DBConfig:
    host: str
    port: int
    database: str
    ingest_user: str
    ingest_password: str
    reader_user: str
    reader_password: str

    def ingest_dsn(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.database} "
            f"user={self.ingest_user} password={self.ingest_password}"
        )

    def reader_dsn(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.database} "
            f"user={self.reader_user} password={self.reader_password}"
        )


def load_db_config() -> DBConfig:
    return DBConfig(
        host=os.getenv("PG_HOST", "localhost"),
        port=int(os.getenv("PG_PORT", "5432")),
        database=os.getenv("PG_DATABASE", "raglab"),
        ingest_user=os.getenv("PG_INGEST_USER", "rag_ingestor"),
        ingest_password=os.getenv("PG_INGEST_PASSWORD", ""),
        reader_user=os.getenv("PG_READER_USER", "rag_reader"),
        reader_password=os.getenv("PG_READER_PASSWORD", ""),
    )


def get_embedding_model_name() -> str:
    return os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
