![AI Learning Copilot](assets/banner.png)

# AI Learning Copilot

Students can ask questions about their PDFs, practice with generated questions, and revisit the topic where their recorded accuracy is lowest. The same passages power answers, multiple-choice quizzes and flashcards. SQLite connects one study session to the next.

**Verified locally:** nine FastAPI routes returned HTTP 200 in one run with real MiniLM embeddings, FAISS and OpenRouter. On two PDFs totaling 24 pages, the application built 146 vectors. Warm semantic retrieval took **19.72 ms median and 25.19 ms P95** over 50 queries. The live answer request through FastAPI took 3.61 seconds on a separate one-page fixture. [API evidence](benchmarks/api.json) · [Retrieval evidence](benchmarks/current.json) · [Technical audit](TECHNICAL_AUDIT.md) · [Résumé and interview notes](RESUME_VERIFIED.md)

## How a study session works

```mermaid
flowchart LR
    Student --> UI[Streamlit: eight views]
    UI -->|HTTP requests| API[FastAPI and Pydantic]
    API --> PDF[PyMuPDF and recursive splitter]
    PDF --> Embed[Local MiniLM]
    Embed --> Store[(SQLite vector and passage records)]
    Store --> Index[FAISS IndexFlatL2]
    API --> Retriever[LangChain MMR]
    Retriever --> Index
    Retriever --> Prompt[Question and excerpts]
    Prompt --> Router[OpenRouter / Gemma 3 27B IT]
    API --> History[(SQLite quiz history)]
```

Upload accepts text-bearing PDFs. The backend archives the file by content hash, preserves its display name and one-based page numbers, and splits each page into chunks of up to 1,000 characters with up to 200 characters of overlap. Re-uploading identical bytes adds zero vectors. Scanned pages require an existing text layer.

```mermaid
flowchart LR
    PDF --> Page[Page text] --> Chunk[Page-local chunks]
    Chunk --> MiniLM[384-dimensional normalized embeddings]
    MiniLM --> DB[(Text, metadata, float32 vectors)]
    DB --> Flat[In-memory FAISS index]
    Q[Question] --> E[Query embedding] --> Flat
    Flat --> Ten[Up to ten nearest candidates]
    Ten --> MMR[Select up to four diverse excerpts]
    MMR --> Answer[Grounded answer and retrieved page references]
```

FAISS performs exact squared-L2 search. Unit-length vectors give the same nearest-neighbor order as cosine similarity. MMR balances query similarity and similarity to already selected passages with weight 0.5. The model receives excerpts and an instruction to acknowledge insufficient evidence. The returned sources identify retrieved pages. Quiz and flashcard generators also retrieve by topic and validate the model's JSON before returning it.

```mermaid
flowchart LR
    Attempt[Streamlit scores selected answers] --> Save[POST /submit-quiz]
    Save --> SQL[(Topic, score, total, timestamp)]
    SQL --> Accuracy[Sum of correct answers / sum attempted per topic]
    Accuracy --> Weak[Report topics below threshold]
    Accuracy --> Lowest[Select lowest historical accuracy]
    Lowest --> Context[Retrieve topic passages]
    Context --> Practice[Generate five revision MCQs]
    Practice --> Attempt
```

History is shared by this installation. Dashboard, Upload PDF, Ask Questions, Generate Quiz, Flashcards, Progress Tracking, Weak Topics and Adaptive Learning all use the backend. Pandas and Plotly render progress over time and topic-level accuracy. The adaptive rule uses recorded scores and also works when all topics exceed the weak-topic threshold.

## Run locally

Use Python 3.11 and run from the repository root. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS/Linux, activate with `source .venv/bin/activate` and copy the example with `cp .env.example .env`. Copy it only for a new installation. Set `OPENROUTER_API_KEY` in the local environment or backend `.env`. Model weights download on first embedding use. A cached model supports offline indexing and retrieval. Generation needs provider access.

```shell
python -m uvicorn src.main:app --host 127.0.0.1 --port 8080
# In a second terminal with the same environment
python -m streamlit run streamlit_app.py
```

Open the UI at `http://localhost:8501`. The backend serves interactive request and response schemas at `http://127.0.0.1:8080/docs`. Streamlit can start a local Uvicorn subprocess when the default loopback API is offline. Set the frontend process variable `API_URL` to use a separately managed backend.

| Setting | Default | Purpose |
|---|---|---|
| OPENROUTER_API_KEY | empty | Backend credential for generation |
| DATA_DIR | data | Parent for archives, vector records and learning history |
| UPLOADS_DIR / FAISS_INDEX_DIR / DB_PATH | uploads / faiss_index / learning.db under DATA_DIR | Optional independent path overrides |
| MAX_UPLOAD_BYTES | 20971520 | Per-file ingest limit |
| MAX_PDF_PAGES / MAX_TEXT_CHARS | 500 / 2000000 | Page and extracted-text limits |
| WEAK_THRESHOLD | 70 | Report rounded topic accuracy strictly below this percentage |
| API_URL | http://127.0.0.1:8080 | Streamlit process environment |

**Existing installations:** if your index contains `index.faiss` and `index.pkl`, set `FAISS_INDEX_DIR=data/faiss_v2`, restart the backend, and upload your original PDFs once. Keep `DB_PATH` pointing at the existing learning database. The new index uses transactional vector records and reconstructs the FAISS index in memory. The application leaves the legacy files in place.

## API reference

Examples use JSON except the multipart upload. GET requests take no body. Request text is trimmed and limited to 4,000 characters. All nine routes are defined in [main.py](src/main.py) with field definitions in [models.py](src/models.py).

| Method and path | Example request body | Successful response |
|---|---|---|
| GET /health | — | `{"status":"ok"}` |
| POST /upload-pdf | multipart field `file=@notes.pdf` | `{message:string,chunks:int}`, new chunks added |
| POST /ask | `{"question":"What is reinforcement learning?"}` | `{answer:string,sources:string[]}` |
| POST /generate-quiz | `{"topic":"Learning methods"}` | Five `{question,options:[four strings],answer}` objects |
| POST /generate-flashcards | `{"topic":"Neural networks"}` | Ten `{front:string,back:string}` objects |
| POST /submit-quiz | `{"topic":"Learning methods","score":3,"total":5}` | `{"message":"Result Saved!"}` |
| GET /progress | — | `{overall_accuracy:number,attempts:[{topic,score,total,created_at}]}` |
| GET /weak-topics | — | Array of `{topic:string,accuracy:number}` |
| GET /adaptive-quiz | — | `{topic,quiz:[MCQs]}` or `{message:string}` for empty history |

```shell
curl -F "file=@notes.pdf" http://127.0.0.1:8080/upload-pdf
curl -H "Content-Type: application/json" -d '{"topic":"Learning methods","score":3,"total":5}' http://127.0.0.1:8080/submit-quiz
curl http://127.0.0.1:8080/weak-topics
```

Invalid PDFs return 400, oversized uploads 413 and invalid request fields 422. Missing study context or incompatible index state can return 409. Model configuration, provider or output errors return 502. SQLite failures return 503. An empty library returns an upload instruction and an empty source list for Q&A.

## Verification and deployment

```shell
python -m unittest discover -s tests -v
python -m benchmarks.retrieval benchmarks/repeated.json
python -m benchmarks.cache
python -m benchmarks.startup
# Optional real OpenRouter calls using invented course material
python -m benchmarks.provider
python -m benchmarks.api
```

The benchmark expects `data/uploads/your_file.pdf` and `data/uploads/RAG.pdf` plus a cached MiniLM model. The second fixture is the 21-page survey arXiv:2312.10997v5. Compare both SHA-256 hashes with the recorded results. The benchmark creates a fresh temporary index. Ten additional passage-labeled questions gave Hit@4 of 0.80 for both retrieval strategies, with mean reciprocal rank of 0.700 for MMR and 0.683 for similarity. [Inputs and results](benchmarks/current.json) · [Passage labels](benchmarks/passages.json)

For a single-user container, build from the project root and mount persistent storage. Make the volume writable by UID 1000. These commands target a host with a running Linux Docker engine.

```shell
docker build -t ai-learning-copilot .
docker run --rm -p 127.0.0.1:7860:7860 --env-file .env -e DATA_DIR=/app/data -v copilot-data:/app/data ai-learning-copilot
```

The image serves Streamlit on port 7860. Its first local session starts FastAPI on loopback. Streamlit hosting also requires backend reachability, a model cache or download access, secrets and persistent storage. The audit verified local application behavior. Hosted backend health and the image build remain unverified.

## Repository guide

| Location | Contents |
|---|---|
| `src/main.py`, `models.py`, `config.py` | HTTP routes, schemas and settings |
| `src/pdf_loader.py`, `embeddings.py`, `vector_store.py` | Extraction, embeddings, persistent records and search |
| `src/rag.py`, `study_items.py`, `quiz_generator.py`, `flashcard_generator.py` | Provider, prompts and output validation |
| `src/database.py`, `progress.py`, `adaptive_learning.py` | Learning history, reporting and topic selection |
| `streamlit_app.py`, `assets/` | UI and project banner |
| `tests/`, `benchmarks/` | Isolated regression suite, evaluation inputs and results |
| `notebooks/`, `data/` | Historical experiments, sample material and local state |
| `pyproject.toml`, `uv.lock`, `requirements.txt` | Direct runtime dependencies, resolved lock and pip export |

## Limits and future work

Run this version for a single trusted learner. Clients share documents and scores, the API trusts submitted totals, and generation sends selected excerpts to OpenRouter. File limits and separate prompt instructions reduce risk but leave PDF decompression, indirect prompt injection and unsupported model statements possible. SQLite serializes writers and exact search holds the corpus in RAM. Priorities for a shared service are per-user authorization and storage, server-side grading, bounded ingestion workers, and broader independently labeled evaluations. OCR would extend coverage to scanned material.

**Author:** Pushkar Chhokar · **License:** [MIT](LICENSE).
