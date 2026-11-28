"""Persist flat-index vectors and document metadata in one SQLite transaction."""

from contextlib import closing
from functools import lru_cache
import hashlib
import json
import sqlite3
from threading import RLock

import faiss
import numpy as np
from langchain_community.docstore.in_memory import InMemoryDocstore
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document

from src.config import settings
from src.embeddings import get_embeddings

_lock = RLock()


def _path():
    path = settings.faiss_index_dir / "vectors.sqlite3"
    if not path.exists() and (path.parent / "index.faiss").exists():
        raise ValueError(
            "Legacy index found. Re-index original PDFs in a fresh DATA_DIR."
        )
    return path


def save_to_vector_store(documents):
    path = _path()
    with _lock, closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS chunks (id TEXT PRIMARY KEY, text TEXT, metadata TEXT, vector BLOB)"
        )
        existing = {row[0] for row in db.execute("SELECT id FROM chunks")}
        pending = {}
        for doc in documents:
            metadata = json.dumps(doc.metadata, sort_keys=True, ensure_ascii=False)
            identity = json.dumps(
                [
                    doc.metadata.get("sha256", doc.metadata["source"]),
                    doc.metadata["page"],
                ]
            )
            key = hashlib.sha256(
                (identity + "\0" + doc.page_content).encode()
            ).hexdigest()
            if key not in existing:
                pending[key] = (doc.page_content, metadata)
        if pending:
            vectors = get_embeddings().embed_documents(
                [text for text, _ in pending.values()]
            )
            db.executemany(
                "INSERT OR IGNORE INTO chunks VALUES (?, ?, ?, ?)",
                (
                    (key, text, metadata, np.asarray(vector, dtype="<f4").tobytes())
                    for (key, (text, metadata)), vector in zip(
                        pending.items(), vectors, strict=True
                    )
                ),
            )
        return db.total_changes


@lru_cache(maxsize=1)
def _load(path, count):
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT id, text, metadata, vector FROM chunks ORDER BY rowid"
        ).fetchall()
    vectors = np.stack([np.frombuffer(row[3], dtype="<f4") for row in rows])
    if vectors.shape[1] != 384 or not np.isfinite(vectors).all():
        raise ValueError("Invalid stored embedding. Re-index the source PDFs.")
    index = faiss.IndexFlatL2(384)
    index.add(vectors)
    docs = {
        key: Document(page_content=text, metadata=json.loads(meta))
        for key, text, meta, _ in rows
    }
    store = FAISS(
        get_embeddings(), index, InMemoryDocstore(docs), dict(enumerate(docs))
    )
    return store.as_retriever(
        search_type="mmr", search_kwargs={"k": 4, "fetch_k": 10, "lambda_mult": 0.5}
    )


def get_retriever():
    path = _path()
    if not path.exists():
        return None
    with _lock, closing(sqlite3.connect(path)) as db:
        count = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        return _load(path, count) if count else None
