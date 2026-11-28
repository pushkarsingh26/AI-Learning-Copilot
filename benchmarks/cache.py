"""Paired cache comparison on the same finalized index, queries and model."""

import json
import os
import tempfile
from pathlib import Path
from statistics import median
from benchmarks.retrieval import ms


def run():
    import faiss
    import torch
    from src.pdf_loader import load_and_split_pdf
    from src.vector_store import save_to_vector_store, get_retriever, _load
    from src.embeddings import get_embeddings

    torch.set_num_threads(2)
    faiss.omp_set_num_threads(1)
    docs = [
        d
        for name in ("your_file.pdf", "RAG.pdf")
        for d in load_and_split_pdf(str(Path("data/uploads", name)))
    ]
    save_to_vector_store(docs)
    queries = json.loads(
        Path("benchmarks/queries.json").read_text(encoding="utf-8-sig")
    )[:5]
    rows = []
    for i, question in enumerate(queries):

        def request():
            return get_retriever().invoke(question)

        row = dict(question=question)
        for mode in ("uncached", "cached") if i % 2 == 0 else ("cached", "uncached"):
            if mode == "uncached":
                _load.cache_clear()
                get_embeddings.cache_clear()
            else:
                get_retriever()
            _, row[mode] = ms(request)
        rows.append(row)
    return dict(
        unit="ms",
        vectors=len(docs),
        rows=rows,
        medians={
            mode: median(r[mode] for r in rows) for mode in ("cached", "uncached")
        },
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        from benchmarks.retrieval import isolate

        isolate(tmp)
        Path("benchmarks/cache.json").write_text(
            json.dumps(run(), indent=2), encoding="utf8"
        )
