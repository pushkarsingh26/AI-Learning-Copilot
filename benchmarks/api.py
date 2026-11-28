"""Exercise the nine ASGI routes with local embeddings and the configured provider."""

import json
import os
from pathlib import Path
import tempfile
import time


def run(folder):
    os.environ.update(
        DATA_DIR=folder,
        DB_PATH=str(Path(folder, "db")),
        UPLOADS_DIR=str(Path(folder, "uploads")),
        FAISS_INDEX_DIR=str(Path(folder, "index")),
        HF_HUB_OFFLINE="1",
    )
    from fastapi.testclient import TestClient
    from src.main import app
    from src.pdf_loader import fitz

    with fitz.open() as pdf:
        pdf.new_page().insert_text(
            (60, 60),
            "Atlas is a six-week course. It meets on Fridays. Students study tides.\nThe final assessment is oral. Students submit two reports. Each report is one page.",
        )
        payload = pdf.tobytes()
    requests = [
        ("GET", "/health", {}),
        ("POST", "/upload-pdf", dict(files={"file": ("atlas.pdf", payload)})),
        ("POST", "/ask", dict(json={"question": "Which day does Atlas meet?"})),
        ("POST", "/generate-quiz", dict(json={"topic": "Atlas"})),
        ("POST", "/generate-flashcards", dict(json={"topic": "Atlas"})),
        ("POST", "/submit-quiz", dict(json={"topic": "Atlas", "score": 2, "total": 5})),
        ("GET", "/progress", {}),
        ("GET", "/weak-topics", {}),
        ("GET", "/adaptive-quiz", {}),
    ]
    records = []
    with TestClient(app) as client:
        for method, path, kwargs in requests:
            start = time.perf_counter()
            response = client.request(method, path, **kwargs)
            records.append(
                dict(
                    path=path,
                    status=response.status_code,
                    seconds=time.perf_counter() - start,
                    body=response.json(),
                )
            )
    return records


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        Path("benchmarks/api.json").write_text(
            json.dumps(run(directory), indent=2), encoding="utf8"
        )
