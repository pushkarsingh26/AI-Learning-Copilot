# AI Learning Copilot | Résumé evidence and interview preparation

**Candidate profile:** Final-year B.Tech in Computer Science and Engineering, Acropolis Institute of Technology and Research, Indore · Class of 2027. These project claims describe the audited local implementation as of 28 November 2026.

## Verified project description

Built a Python study application that retrieves passages from uploaded PDFs, answers questions with page references and generates quizzes and flashcards. A Streamlit client records quiz scores through FastAPI. SQLite aggregates historical performance, and the backend retrieves new study material for the learner's lowest-accuracy topic.

**Executable stack:** Python, FastAPI, Uvicorn, Pydantic, Streamlit, Requests, Pandas, Plotly, PyMuPDF, LangChain, Hugging Face sentence-transformers/all-MiniLM-L6-v2, PyTorch, NumPy, FAISS CPU, SQLite via sqlite3, and OpenRouter through ChatOpenAI. Model used for the live probes: google/gemma-3-27b-it. [Dependencies](pyproject.toml) · [Provider configuration](src/rag.py)

## Achievements and evidence

| Defensible statement | Scope and evidence |
|---|---|
| Nine operational application endpoints | Nine HTTP 200 responses in an in-process ASGI run with real PDF bytes, local embeddings and live model calls. [Responses](benchmarks/api.json) |
| Indexed 146 chunks from two PDFs totaling 24 pages | 111,193 extracted characters, 384-dimensional normalized vectors; original whole-document splitter produced 145 chunks. This is a tested workload, not a capacity ceiling. [Final](benchmarks/current.json) · [Baseline](benchmarks/baseline.json) |
| Measured 19.72 ms median and 25.19 ms P95 warm semantic retrieval | 50 sequential queries, embedding plus FAISS search, MMR and document lookup, CPU. Median raw FAISS search was 0.073 ms. Live API Q&A took 3.61 s on a separate fixture. [Timings](benchmarks/current.json) · [API](benchmarks/api.json) |
| Evaluated two retrieval strategies against ten passage labels | MMR achieved Hit@4 0.80, Precision@4 0.20, Recall@4 0.80, MRR@4 0.70; mean of 4.0 distinct pages versus 3.4 for similarity. No absolute gain in Hit@4. [Labels](benchmarks/passages.json) · [Ranked results](benchmarks/current.json) |
| Reduced repeated setup cost on the same 146-vector index | Median index acquisition plus semantic retrieval was 141.62 ms with both caches cleared and 13.67 ms with them primed across five paired queries. [Paired results](benchmarks/cache.json) |
| Implemented deterministic adaptive practice | A score of 2/5 persisted as 40%, qualified for the weak-topic report and selected the same topic for revision. Multi-topic weighted selection and restart persistence are covered in tests. [Live run](benchmarks/api.json) · [Tests](tests/test_app.py) |
| Verified structured learning outputs | Live generation returned schema-valid sets of five MCQs and ten flashcards. Short source material produced repetitive concepts even when question strings were distinct. [Responses](benchmarks/provider.json) |
| Passed 17 regression tests | 498 of 680 executable statements covered across backend and UI (73.24%). Includes a full UI scoring interaction and prevention of resaving on rerun. [Suite](tests/test_app.py) · [Coverage](benchmarks/coverage.json) ? [Test run](benchmarks/tests.json) |

## Recommended four bullets for the main AI Engineer résumé

- Engineered a PDF learning assistant with page-level citations, 384-dimensional MiniLM embeddings and FAISS MMR retrieval across a 24-page, 146-chunk evaluation corpus.
- Benchmarked 50 warm semantic retrievals at 19.72 ms median and 25.19 ms P95 on CPU, timing query embedding and vector search separately from generation.
- Evaluated MMR and similarity search against ten passage-labeled questions, observing 0.80 Hit@4 for both and 4.0 versus 3.4 distinct source pages per result set.
- Implemented adaptive quiz generation across a nine-endpoint FastAPI service, using weighted historical topic accuracy to retrieve passages and generate targeted practice.

## Role-specific ATS bullets

### AI Engineer

- Developed a local MiniLM embedding pipeline that indexed two PDFs into 146 normalized, page-attributed vectors.
- Evaluated passage retrieval with Hit@4, Precision@4, Recall@4 and reciprocal rank using fixed questions and source-text labels.
- Measured 19.72 ms median semantic retrieval latency over 50 CPU queries and isolated the cost of query embedding.
- Implemented history-driven topic selection and validated the retrieval-to-quiz path with real OpenRouter calls.

### Generative AI Engineer

- Integrated Gemma 3 27B IT through OpenRouter and LangChain for document-grounded answers, quizzes and flashcards.
- Designed prompts with page-labeled evidence and evaluated both an answerable course question and an unanswerable tuition question against a synthetic lesson.
- Enforced Pydantic validation for five-question MCQ sets and ten-card batches, including answer membership and repeated question checks.
- Implemented provider timeouts and bounded retries, and exercised missing credentials, malformed generation and provider failures in isolated tests.

### RAG Engineer

- Implemented page-local recursive splitting with a 1,000-character target and 200-character overlap, preserving page attribution through retrieval.
- Built an exact FAISS IndexFlatL2 over normalized MiniLM embeddings, reranking up to ten candidates with MMR to select four passages.
- Compared MMR with nearest-neighbor retrieval on ten labeled questions, measuring mean reciprocal rank of 0.700 versus 0.683.
- Reduced median index acquisition plus retrieval from 141.62 to 13.67 ms in five paired cache-cleared and cache-primed measurements on the same corpus.

### Python Backend Developer

- Implemented and exercised nine FastAPI routes for PDF ingestion, Q&A, generated practice, quiz submission and progress analytics.
- Designed a transactional SQLite vector store with digest-based duplicate prevention and process-local FAISS reconstruction.
- Validated quiz scores, bounded uploads, and returned typed errors for invalid documents, generation failures and unavailable storage.
- Tested weighted progress calculations, deterministic weakest-topic selection and quiz-history persistence across Python process restarts.

### Software Development Engineer

- Connected eight Streamlit views to a FastAPI service and verified navigation using Streamlit's application test harness.
- Prevented Streamlit reruns from recording a submitted quiz multiple times and verified the fix through the scored UI flow.
- Replaced pickle-based index loading with transactional vector and passage records, preserving local exact nearest-neighbor search.
- Built a 17-test regression suite spanning the API, storage and study UI, with 73.24% statement coverage across the measured application modules.

## Technical interview preparation

**Architecture walkthrough.** The UI sends PDFs and questions to FastAPI over HTTP. Upload parsing runs in a worker thread, and page-local chunks are embedded locally. SQLite persists text, metadata and vectors. A cached in-memory FAISS index serves retrieval. OpenRouter receives the question or topic and selected passages. The separate quiz-history database records scores and supplies the weakest topic for the next revision quiz. The two databases serve different access patterns. [Architecture and API](README.md) · [Audit](TECHNICAL_AUDIT.md)

| # | Likely question | Answer grounded in this project |
|---:|---|---|
| 1 | How does one upload become searchable? | The route streams bytes to a temporary file, computes a digest, validates the PDF, splits extracted text by page and archives the original. It embeds new chunks and commits their vectors and metadata together. |
| 2 | Why MiniLM? | It provides local sentence embeddings with 384 coordinates. That kept vector storage and CPU inference manageable in this workload. There was no comparison establishing it as the best model for these PDFs. |
| 3 | Why FAISS? | Exact local nearest-neighbor search was straightforward at 146 vectors and required no separate service. I measured median raw top-ten search of 0.073 ms; embedding dominated query time. |
| 4 | How do L2 and cosine relate here? | For unit vectors, squared L2 distance is 2 minus twice the cosine similarity. Minimizing distance orders candidates by decreasing cosine similarity. Normalization is explicit on encode. |
| 5 | Why use MMR? | Related chunks can repeat one passage. MMR considers query relevance and similarity to already selected items. Both methods hit eight labels here; MMR increased distinct pages per query from 3.4 to 4.0. |
| 6 | How do k, fetch_k and lambda affect results? | FAISS returns up to ten candidates. MMR picks up to four, using a 0.5 balance between relevance and redundancy. Fewer available chunks mean fewer results. These defaults were measured, without a parameter sweep. |
| 7 | Why split inside each page? | A chunk maps back to one citation. The 1,000-character target and 200-character overlap preserve some adjacent context while bounding passage size. Page breaks can split an argument, and overlap repeats text. |
| 8 | How do you handle scans or tables? | PyMuPDF extracts the existing text layer. Blank images yield no text, and a fully unreadable document is rejected. Complex reading order, OCR and table reconstruction remain limitations. |
| 9 | What happens on repeated uploads? | SHA-256 identifies file content. A unique key derived from file identity, page and chunk text prevents duplicate vectors. Re-uploading identical bytes with a different name retains the first stored label. |
| 10 | What state survives a restart? | SQLite stores float32 arrays, passages and metadata; the process reconstructs FAISS when needed. Scores live in a separate SQLite file. The suite checks a saved score from another Python process. |
| 11 | Why change index persistence? | The old workflow enabled pickle deserialization. Persisting numeric arrays and JSON removes that load path. Existing installations can point the index setting at a fresh directory and rebuild from the PDFs while retaining score history. |
| 12 | How did you measure latency? | I built a clean index, timed its first query, warmed it, then invoked the same retriever for 50 fixed queries. Embedding and raw search were timed separately. No model generation occurred inside those retrieval timings. |
| 13 | Can you defend the 19 ms/27 ms claim? | The original rows give 19.05 ms median and 26.62 ms P95. That script did not capture final index size. My final clean run measured 19.72/25.19 ms on 146 vectors. I would quote the final run with its scope. |
| 14 | What were the bottlenecks? | In the final run query embedding had a median of 15.93 ms. Raw FAISS search had a median of 0.073 ms. Live generation took seconds. Rebuilding the model and store also added setup cost. |
| 15 | How did you verify the cache benefit? | I used the same final corpus and five questions twice, alternating measurement order. Clearing both process caches yielded a 141.62 ms median; priming them gave 13.67 ms. This is a small paired local experiment. |
| 16 | How did you establish ground truth? | Each quality case identifies a question, PDF, page and evidence substring. The evaluation asserts that the corpus contains each target before scoring. Ten labels across two PDFs leave alternate relevant passages under-labeled. |
| 17 | Why can precision be 0.20 when Hit@4 is 0.80? | Eight of ten queries found the one labeled passage. The denominator for precision was 40 returned slots. Only eight slots matched labels; additional useful but unlabeled passages received no credit. |
| 18 | How do you mitigate hallucination? | The system instruction constrains the answer to excerpts and requests abstention on insufficient evidence. A live tuition question triggered abstention. Sources show retrieved pages; there is no independent claim verifier. |
| 19 | How do you check quiz and flashcard quality? | Validate the JSON array, exact item count, nonempty fields, four distinct options and an answer present in those options. Reject exact repeated prompts. Live samples showed differently worded cards can still test the same fact. |
| 20 | How is the quiz scored? | Streamlit compares each selected option with the generated answer key and submits topic, score and total. FastAPI validates the bounds. Because the client supplies the score, this design suits personal practice. |
| 21 | What makes the quiz adaptive? | SQL ranks topics by rounded total correct divided by total attempted. The lowest topic becomes the retrieval query and generation topic. A separate cutoff identifies weak topics. No training step or learned learner model is involved. |
| 22 | Why weight accuracy by attempted questions? | A one-question quiz and a ten-question quiz should contribute in proportion to their question counts. Both the overall and per-topic queries divide sums. Percentages and attempt history can therefore be explained from stored rows. |
| 23 | How are provider failures handled? | ChatOpenAI uses a 45-second timeout and one retry. Missing credentials, failed provider calls and invalid generated content are mapped to bounded generation errors. Tests simulate those conditions separately from paid live calls. |
| 24 | How did you verify the frontend and API? | A live ASGI run exercised all nine routes with real retrieval and generation. Deterministic tests exercised eight Streamlit views and submitted a five-question quiz through the API, then checked a rerun left one attempt. Hosted backend health remains unverified. |
| 25 | What would you change before wider deployment? | Add authentication, tenant-scoped retrieval and scores, server-side grading and attempt identifiers. Isolate and quota ingestion, measure memory and concurrent load, test restores, and broaden independent relevance and answer evaluations. |

For interviews, keep the three denominators explicit: **50 latency queries**, **10 passage-labeled quality questions**, and **two sampled Q&A cases in the dedicated provider probe**. The separate nine-route run adds one live Q&A example. Each supports a different claim.
