import json, os, tempfile, time
from pathlib import Path
from importlib.metadata import version
import numpy as np
from statistics import median


def isolate(tmp):
    os.environ.update(
        DATA_DIR=tmp,
        DB_PATH=str(Path(tmp, "db")),
        UPLOADS_DIR=str(Path(tmp, "uploads")),
        FAISS_INDEX_DIR=str(Path(tmp, "index")),
        HF_HUB_OFFLINE="1",
    )


def ms(fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    return result, (time.perf_counter() - start) * 1000


def summary(values):
    return dict(
        zip(
            ("min", "mean", "median", "p95", "max"),
            map(
                float,
                [
                    min(values),
                    np.mean(values),
                    median(values),
                    np.percentile(values, 95),
                    max(values),
                ],
            ),
        )
    )


def run(baseline=False):
    from src.pdf_loader import load_and_split_pdf
    from src.vector_store import save_to_vector_store, get_retriever
    import fitz, torch, faiss, platform, hashlib

    torch.set_num_threads(2)
    faiss.omp_set_num_threads(1)
    docs, files = [], []
    for filename in ("your_file.pdf", "RAG.pdf"):
        path = Path("data/uploads", filename)
        chunks, duration = ms(load_and_split_pdf, str(path))
        with fitz.open(path) as pdf:
            files.append(
                dict(
                    name=filename,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    pages=len(pdf),
                    characters=sum(len(p.get_text()) for p in pdf),
                    chunks=len(chunks),
                    processing_ms=duration,
                )
            )
        docs.extend(chunks)
    _, build = ms(save_to_vector_store, docs)
    retriever, load = ms(get_retriever)
    vs = retriever.vectorstore
    queries = json.loads(
        Path("benchmarks/queries.json").read_text(encoding="utf-8-sig")
    )
    _, first = ms(retriever.invoke, queries[0])
    rows = []
    for query in queries:
        found, total = ms(retriever.invoke, query)
        vector, embed = ms(vs.embeddings.embed_query, query)
        _, search = ms(vs.index.search, np.asarray([vector], dtype="float32"), 10)
        rows.append(
            dict(
                query=query,
                retrieval_ms=total,
                embedding_ms=embed,
                search_ms=search,
                returned=len(found),
            )
        )
    # Time the request path independently, including acquiring the retriever each time.
    request = []
    for query in queries[:5]:
        _, elapsed = ms(lambda: get_retriever().invoke(query))
        request.append(elapsed)
    result = dict(
        cpu=os.getenv("PROCESSOR_IDENTIFIER", platform.processor()),
        platform=platform.platform(),
        python=platform.python_version(),
        versions={
            p: version(p)
            for p in [
                "torch",
                "faiss-cpu",
                "sentence-transformers",
                "langchain-community",
                "PyMuPDF",
            ]
        },
        torch_threads=2,
        faiss_threads=1,
        files=files,
        mean_chunk_chars=np.mean([len(d.page_content) for d in docs]),
        vectors=vs.index.ntotal,
        dimension=vs.index.d,
        index_type=type(vs.index).__name__,
        build_ms=build,
        retriever_load_ms=load,
        first_query_ms=first,
        rows=rows,
        stats={
            k: summary([r[k] for r in rows])
            for k in ["retrieval_ms", "embedding_ms", "search_ms"]
        },
        request_path_first_five_ms=request,
    )
    if baseline:
        return result
    from benchmarks.quality import evaluate

    result["quality"] = evaluate(vs, docs)
    # Separate stage timings using the same chunks and a warmed model.
    vectors, result["warm_document_embedding_ms"] = ms(
        vs.embeddings.embed_documents, [d.page_content for d in docs]
    )
    array = np.asarray(vectors, dtype="float32")
    _, result["flat_add_ms"] = ms(faiss.IndexFlatL2(array.shape[1]).add, array)
    result["norm_range"] = [
        float(x)
        for x in (
            np.linalg.norm(array, axis=1).min(),
            np.linalg.norm(array, axis=1).max(),
        )
    ]
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Time an original checkout without page-labeled quality evaluation",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        isolate(tmp)
        args.output.write_text(
            json.dumps(run(args.baseline), indent=2), encoding="utf8"
        )
