"""Measure a fresh interpreter loading a persisted index and cached model weights."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from benchmarks.retrieval import isolate


def child():
    import faiss
    import torch
    from src.vector_store import get_retriever
    torch.set_num_threads(2)
    faiss.omp_set_num_threads(1)
    start = time.perf_counter()
    retriever = get_retriever()
    loaded = time.perf_counter()
    question = "What is machine learning?"
    retriever.invoke(question)
    first = time.perf_counter()
    retriever.invoke(question)
    print(json.dumps(dict(model_and_index_ms=(loaded-start)*1000,
                          first_query_ms=(first-loaded)*1000,
                          second_query_ms=(time.perf_counter()-first)*1000,
                          vectors=retriever.vectorstore.index.ntotal)), flush=True)


def run():
    from src.pdf_loader import load_and_split_pdf
    from src.vector_store import save_to_vector_store
    docs = [doc for name in ("your_file.pdf","RAG.pdf")
            for doc in load_and_split_pdf(str(Path("data/uploads",name)))]
    save_to_vector_store(docs)
    start = time.perf_counter()
    proc = subprocess.Popen([sys.executable,"-m","benchmarks.startup","--child"],
                            stdout=subprocess.PIPE,text=True)
    line = proc.stdout.readline()
    elapsed = (time.perf_counter()-start)*1000
    if proc.wait() != 0:
        raise RuntimeError("Cold-start subprocess failed")
    result = json.loads(line)
    result["spawn_through_second_query_ms"] = elapsed
    return result


if __name__=="__main__":
    if "--child" in sys.argv:
        child()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            isolate(tmp)
            Path("benchmarks/startup.json").write_text(json.dumps(run(),indent=2),encoding="utf8")
