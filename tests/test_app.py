"""Run with python -m unittest discover -s tests -v from the repository root."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = tempfile.TemporaryDirectory()
os.environ.update(
    DATA_DIR=ROOT.name,
    DB_PATH=str(Path(ROOT.name, "learning.db")),
    UPLOADS_DIR=str(Path(ROOT.name, "uploads")),
    FAISS_INDEX_DIR=str(Path(ROOT.name, "index")),
    HF_HUB_OFFLINE="1",
    OPENROUTER_API_KEY="",
)

from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from src.main import app
from src.config import settings
from src.pdf_loader import fitz
from src import vector_store
from src.database import init_db
from src.rag import get_llm, GenerationError


class FixedEmbedding(Embeddings):
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        return [1.0] + [0.0] * 383


def pdf_bytes(text="A lesson on gravity."):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 60), text)
        return doc.tobytes()


def sample(kind):
    if kind == "quiz":
        return [
            dict(question=f"Question {i}", options=list("ABCD"), answer="B")
            for i in range(5)
        ]
    return [dict(front=f"Term {i}", back="Meaning") for i in range(10)]


class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for key in ("uploads_dir", "faiss_index_dir", "db_path"):
            value = root / key
            if key != "db_path":
                value.mkdir()
            self.enterContext(patch.object(settings, key, value))
        init_db()
        self.enterContext(
            patch("src.vector_store.get_embeddings", return_value=FixedEmbedding())
        )
        self.client = self.enterContext(TestClient(app))

    def upload(self, name="lesson.pdf", data=None):
        return self.client.post(
            "/upload-pdf", files={"file": (name, pdf_bytes() if data is None else data)}
        )

    def test_routes_and_health(self):
        self.assertEqual(len(app.openapi()["paths"]), 9)
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_invalid_pdfs(self):
        for filename, data in [
            ("plain.txt", b"text"),
            ("broken.pdf", b"broken"),
            ("blank.pdf", pdf_bytes("")),
            ("empty.pdf", b""),
        ]:
            with self.subTest(filename=filename):
                self.assertEqual(self.upload(filename, data).status_code, 400)

    def test_size_limit(self):
        with patch.object(settings, "max_upload_bytes", 50):
            self.assertEqual(self.upload().status_code, 413)

    def test_duplicate_and_multiple_documents(self):
        data = pdf_bytes()
        self.assertEqual(self.upload("one.PDF", data).json()["chunks"], 1)
        self.assertEqual(self.upload("alias.pdf", data).json()["chunks"], 0)
        self.assertEqual(
            self.upload("two.pdf", pdf_bytes("Study tides.")).json()["chunks"], 1
        )
        self.assertEqual(vector_store.get_retriever().vectorstore.index.ntotal, 2)

    def test_empty_index(self):
        self.assertEqual(
            self.client.post("/ask", json={"question": "Gravity?"}).json()["sources"],
            [],
        )
        self.assertEqual(
            self.client.post("/generate-quiz", json={"topic": "Gravity"}).status_code,
            409,
        )
        self.assertIn("message", self.client.get("/adaptive-quiz").json())

    def test_legacy_store(self):
        (settings.faiss_index_dir / "index.faiss").touch()
        self.assertEqual(
            self.client.post("/ask", json={"question": "Gravity?"}).status_code, 409
        )

    def test_bad_vector(self):
        self.upload()
        with sqlite3.connect(settings.faiss_index_dir / "vectors.sqlite3") as db:
            db.execute("UPDATE chunks SET vector=?", (bytes(8),))
        db.close()
        self.assertEqual(
            self.client.post("/ask", json={"question": "Help?"}).status_code, 409
        )

    def test_qa_prompt_and_citation(self):
        self.upload()
        with patch("src.rag.get_llm") as llm:
            llm.return_value.invoke.return_value = SimpleNamespace(
                content="  Gravity  "
            )
            result = self.client.post(
                "/ask", json={"question": "What is the lesson?"}
            ).json()
            prompt = str(llm.return_value.invoke.call_args)
            self.assertIn("What is the lesson?", prompt)
            self.assertIn("A lesson on gravity.", prompt)
            self.assertEqual(
                result, {"answer": "Gravity", "sources": ["lesson.pdf (p. 1)"]}
            )

    def test_key_and_provider_failures(self):
        with self.assertRaises(GenerationError):
            get_llm()
        self.upload()
        with patch("src.rag.get_llm") as llm:
            llm.return_value.invoke.side_effect = TimeoutError()
            self.assertEqual(
                self.client.post("/ask", json={"question": "Hi?"}).status_code, 502
            )

    def test_structured_generation(self):
        self.upload()
        for kind in ("quiz", "flashcards"):
            items = sample(kind)
            with patch("src.study_items.generate_text", return_value=json.dumps(items)):
                self.assertEqual(
                    self.client.post(
                        "/generate-" + kind, json={"topic": "gravity"}
                    ).json(),
                    items,
                )

    def test_bad_generation(self):
        self.upload()
        quiz = sample("quiz")
        quiz[0]["answer"] = "Z"
        for kind, raw in [
            ("quiz", "nonsense"),
            ("quiz", json.dumps(quiz)),
            ("flashcards", json.dumps([sample("flashcards")[0]] * 10)),
        ]:
            with patch("src.study_items.generate_text", return_value=raw):
                self.assertEqual(
                    self.client.post(
                        "/generate-" + kind, json={"topic": "gravity"}
                    ).status_code,
                    502,
                )

    def test_invalid_inputs(self):
        for score, total in [(1, 0), (-1, 1), (4, 3)]:
            self.assertEqual(
                self.client.post(
                    "/submit-quiz", json=dict(topic="x", score=score, total=total)
                ).status_code,
                422,
            )
        self.assertEqual(
            self.client.post("/ask", json={"question": " "}).status_code, 422
        )

    def test_progress_and_adaptive(self):
        for topic, score, total in [
            ("light", 1, 1),
            ("gravity", 0, 3),
            ("gravity", 1, 1),
        ]:
            self.assertEqual(
                self.client.post(
                    "/submit-quiz", json=dict(topic=topic, score=score, total=total)
                ).status_code,
                200,
            )
        self.assertEqual(self.client.get("/progress").json()["overall_accuracy"], 40)
        self.assertEqual(
            self.client.get("/weak-topics").json(), [dict(topic="gravity", accuracy=25)]
        )
        self.upload()
        with patch(
            "src.study_items.generate_text", return_value=json.dumps(sample("quiz"))
        ) as model:
            self.assertEqual(
                self.client.get("/adaptive-quiz").json()["topic"], "gravity"
            )
            self.assertIn("A lesson on gravity", model.call_args.args[1])

    def test_restart(self):
        self.client.post("/submit-quiz", json=dict(topic="gravity", score=2, total=3))
        env = dict(os.environ, DB_PATH=str(settings.db_path))
        result = subprocess.check_output(
            [
                sys.executable,
                "-c",
                "from src.progress import get_progress; print(get_progress()['overall_accuracy'])",
            ],
            env=env,
            text=True,
        )
        self.assertEqual(result.strip(), "66.67")

    def test_ui_navigation(self):
        from streamlit.testing.v1 import AppTest

        with (
            patch.dict(os.environ, API_URL="http://test"),
            patch("requests.get") as get,
        ):
            get.return_value.status_code = 503
            ui = AppTest.from_file("streamlit_app.py").run(timeout=30)
            for page in ui.sidebar.radio[0].options:
                ui.sidebar.radio[0].set_value(page).run()
                self.assertFalse(list(ui.exception), page)

    def test_ui_scores_once_per_quiz(self):
        from streamlit.testing.v1 import AppTest

        self.upload()
        with (
            patch.dict(os.environ, API_URL="http://testserver"),
            patch("requests.get", self.client.get),
            patch("requests.post", self.client.post),
            patch(
                "src.study_items.generate_text", return_value=json.dumps(sample("quiz"))
            ),
        ):
            ui = AppTest.from_file("streamlit_app.py").run(timeout=30)
            ui.sidebar.radio[0].set_value("Generate Quiz").run()
            ui.text_input[0].set_value("Gravity")
            ui.button[0].click().run()
            for radio in ui.main.radio:
                radio.set_value("B")
            ui.button[-1].click().run()
            ui.run()
            self.assertFalse(list(ui.exception))
            attempts = self.client.get("/progress").json()["attempts"]
            self.assertEqual([(r["score"], r["total"]) for r in attempts], [(5, 5)])

    def test_per_page_chunks(self):
        from src.pdf_loader import load_and_split_pdf

        path = settings.uploads_dir / "pages.pdf"
        with fitz.open() as pdf:
            for page_id in (1, 2):
                page = pdf.new_page()
                for line in range(30):
                    page.insert_text(
                        (42, 40 + 18 * line),
                        f"Page {page_id} lesson {line}: words for the text splitting example.",
                    )
            pdf.save(path)
        docs = load_and_split_pdf(str(path))
        self.assertGreater(len(docs), 2)
        self.assertEqual({d.metadata["page"] for d in docs}, {1, 2})
        self.assertTrue(all(0 < len(d.page_content) <= 1000 for d in docs))
