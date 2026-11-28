import hashlib
import sqlite3
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.responses import JSONResponse
from src import models
from src.config import settings
from src.pdf_loader import load_and_split_pdf, fitz
from src.vector_store import save_to_vector_store
from src.rag import ask_question, GenerationError
from src.quiz_generator import generate_quiz
from src.flashcard_generator import generate_flashcards
from src.progress import submit_quiz_result, get_progress, get_weak_topics
from src.adaptive_learning import generate_adaptive_quiz

app = FastAPI(title="AI Learning Copilot")


@app.exception_handler(GenerationError)
async def generation_error(request: Request, exc: GenerationError):
    return JSONResponse({"detail": str(exc)}, status_code=502)


@app.get("/health", response_model=models.HealthResponse)
def health_check():
    return {"status": "ok"}


@app.post("/upload-pdf", response_model=models.UploadResponse)
def upload_pdf(file: UploadFile = File(...)):
    name = (file.filename or "").replace("\\", "/").split("/")[-1]
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported.")
    digest = hashlib.sha256()
    size = 0
    temp = None
    try:
        with NamedTemporaryFile(
            dir=settings.uploads_dir, delete=False, suffix=".pdf"
        ) as dest:
            temp = Path(dest.name)
            while block := file.file.read(1024 * 1024):
                size += len(block)
                if size > settings.max_upload_bytes:
                    raise HTTPException(413, "PDF exceeds upload limit.")
                digest.update(block)
                dest.write(block)
        try:
            documents = load_and_split_pdf(str(temp), source=name)
        except (fitz.FileDataError, ValueError, RuntimeError) as exc:
            raise HTTPException(
                400, "PDF is unreadable, encrypted, or exceeds the page or text limit."
            ) from exc
        if not documents:
            raise HTTPException(400, "No readable text found in PDF.")
        for doc in documents:
            doc.metadata["sha256"] = digest.hexdigest()
        # Archive first so every committed vector can be rebuilt after a failure.
        os.replace(temp, settings.uploads_dir / (digest.hexdigest() + ".pdf"))
        chunks = save_to_vector_store(documents)
        return {"message": "PDF processed successfully", "chunks": chunks}
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


@app.exception_handler(sqlite3.DatabaseError)
async def database_error(request: Request, exc: sqlite3.DatabaseError):
    logging.getLogger(__name__).error("Storage failure (%s)", type(exc).__name__)
    return JSONResponse(
        {"detail": "Storage unavailable. Check the database or restore a backup."},
        status_code=503,
    )


@app.exception_handler(ValueError)
async def invalid_state(request: Request, exc: ValueError):
    logging.getLogger(__name__).warning("Unavailable study or index state")
    return JSONResponse(
        {
            "detail": "Index unavailable. For a legacy index, set FAISS_INDEX_DIR to a fresh directory and re-upload the original PDFs."
        },
        status_code=409,
    )


@app.post("/ask", response_model=models.AskResponse)
def ask(request: models.AskRequest):
    return ask_question(request.question)


@app.post("/generate-quiz", response_model=list[models.QuizOption])
def quiz(request: models.QuizRequest):
    return generate_quiz(request.topic)


@app.post("/generate-flashcards", response_model=list[models.FlashcardResponse])
def flashcards(request: models.QuizRequest):
    return generate_flashcards(request.topic)


@app.post("/submit-quiz", response_model=models.Message)
def submit_quiz(request: models.SubmitQuizRequest):
    return submit_quiz_result(request.topic, request.score, request.total)


@app.get("/progress", response_model=models.ProgressResponse)
def progress():
    return get_progress()


@app.get("/weak-topics", response_model=list[models.WeakTopic])
def weak_topics():
    return get_weak_topics()


@app.get("/adaptive-quiz", response_model=models.AdaptiveQuizResponse | models.Message)
def adaptive_quiz():
    return generate_adaptive_quiz()
