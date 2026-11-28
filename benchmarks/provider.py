"""Optional live smoke evaluation with generated public test text only."""

import json
import os
import tempfile
import time
from pathlib import Path


def run():
    from src import rag
    from src.quiz_generator import generate_quiz
    from src.flashcard_generator import generate_flashcards
    from src.pdf_loader import fitz, load_and_split_pdf
    from src.vector_store import save_to_vector_store

    path = Path(os.environ["DATA_DIR"], "lesson.pdf")
    with fitz.open() as pdf:
        pdf.new_page().insert_text(
            (72, 72),
            "The Atlas course runs for six weeks. Its final assessment is an oral exam.",
        )
        pdf.save(path)
    save_to_vector_store(load_and_split_pdf(str(path)))
    results = []
    for label, fn, question in [
        ("answerable", rag.ask_question, "How long is the Atlas course?"),
        ("unanswerable", rag.ask_question, "How much is Atlas tuition?"),
        ("quiz", generate_quiz, "Atlas course"),
        ("flashcards", generate_flashcards, "Atlas course"),
    ]:
        start = time.perf_counter()
        try:
            output = fn(question)
            result = dict(status="ok", output=output)
        except rag.GenerationError as exc:
            result = dict(status="blocked", error=str(exc))
        results.append(
            dict(
                case=label,
                question=question,
                seconds=time.perf_counter() - start,
                **result,
            )
        )
    return results


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        from benchmarks.retrieval import isolate

        isolate(tmp)
        Path("benchmarks/provider.json").write_text(
            json.dumps(run(), indent=2), encoding="utf8"
        )
