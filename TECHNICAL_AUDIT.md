# AI Learning Copilot technical audit

**28 November 2026 · local Windows checkout at base revision `10c5b84`**  
All nine application routes ran successfully with real retrieval, disposable SQLite storage and live OpenRouter generation. The strongest reproducible evidence is the complete upload-to-answer path, the separation of vector search from semantic retrieval latency, and the history-driven revision quiz. A shared corpus and shared grading history limit this implementation to a trusted single-user installation. [Route-by-route evidence](benchmarks/api.json)

## Capability assessment

| Area | Status | Implementation and evidence |
|---|---|---|
| PDF ingestion | Fully implemented and verified for text-bearing PDFs | Synchronous FastAPI handler uses the worker pool. PyMuPDF parses the file, the recursive splitter works per page, a SHA-256 archive preserves the bytes. Multiple files, duplicates, blank pages, unsupported input, corrupt input and size limits exercised. Source and one-based page survive retrieval. `src/main.py:34`, `src/pdf_loader.py:13` |
| PDF cleanup and validation | Partially implemented | Whitespace trimming and NUL removal. Limits on bytes, pages and text. Password and page/text limit checks inspected. No OCR, table reconstruction, dehyphenation, or sandboxed parser. |
| Embeddings | Fully implemented and verified | HuggingFaceEmbeddings wraps local sentence-transformers/all-MiniLM-L6-v2. Batch size 32, explicit normalization. Measured dimension 384 and vector norms approximately 0.99999994–1.00000012. Model reused inside the process. `src/embeddings.py:6` |
| Indexing and search | Fully implemented and verified | Float32 vectors, text and JSON metadata persist together in SQLite. Each process reconstructs an exact FAISS IndexFlatL2; a cached retriever refreshes when the append-only row count changes. Multiple-document indexing, deduplication and malformed vector rejection exercised. `src/vector_store.py:31`, `:69`, `:91` |
| Retrieval | Fully implemented and verified | Squared-L2 candidates, cosine-based MMR with k=4, fetch_k=10 and lambda=0.5. Candidate counts shrink on small corpora. Ranked chunks enter the context; duplicate page labels collapse in the sources list. No public metadata filter, relevance cutoff, hybrid search or learned reranker. |
| Q&A | Fully implemented and verified on sampled inputs | System instruction treats excerpts as evidence. Output contains answer text and retrieved page labels. A live fixture produced the correct duration and an abstention. Attribution is retrieval-level; entailment of every generated statement is unchecked. `src/rag.py:15`, `:29`, `:50` |
| Quizzes and flashcards | Fully implemented and verified for schema and generation | Topic and retrieved context feed ChatOpenAI via OpenRouter, model google/gemma-3-27b-it, temperature 0.3, up to 2,000 output tokens, 45-second timeout and one retry. Five MCQs with four distinct choices and an exact matching answer; ten front/back pairs. Duplicate stems/fronts rejected after trimming and case-folding. No correctness oracle, semantic deduplication or answer explanations. `src/models.py:30`, `src/study_items.py:8` |
| Adaptive learning | Fully implemented and verified | Group SQL history by topic, rank rounded weighted accuracy, break ties by topic, retrieve passages for the lowest topic, generate another quiz. Weak-topic reporting uses a configurable cutoff, default 70%. Adaptive selection proceeds even above the cutoff. This is historical, deterministic personalization. `src/progress.py:46`, `src/adaptive_learning.py:5` |
| Analytics | Fully implemented and verified | Correct/attempted totals, newest-first attempt history, topic scores, and restart persistence. Standard-library sqlite3 executes parameterized SQL. SQLAlchemy appears transitively; application ORM models are absent. |
| UI | Eight views verified locally; visual responsiveness partially verified | Streamlit AppTest exercised navigation and a scored five-question interaction through the API. Dashboard, upload, Q&A, quiz, flashcard expanders, Plotly progress, weak topics and adaptive quiz call FastAPI with Requests. Spinners and error messages are present. Browser viewport and accessibility testing remain open. `streamlit_app.py:80` onward |
| Hosting | Implemented but not runtime verified | Docker binds the backend to loopback. Streamlit can launch a default local backend or call API_URL. The public landing URL returned HTTP 200, but the browser host was unavailable for checking dashboard/backend state. Docker CLI was installed; its Linux engine named pipe was absent. |
| Unimplemented | Not implemented | Identity, document ACLs, per-user analytics, server-side answer grading, trained personalization, automated recommendations beyond topic selection, OCR and production load testing. |
| Test doubles | Mock only in deterministic tests | Fixed embedding vectors and controlled provider responses isolate validation and failure behavior. The production UI and service modules call the real backend and configured provider. |

The README includes the three architecture diagrams, environment settings and all nine request/response contracts. Notebook experiments use separate settings and models. The first notebook's 500/100 splitting, k=2 and historical model do not describe the application. The second illustrates a separate local quiz database. Both notebook databases and application data were inspected read-only where applicable.

## Baseline, reproduction and latency

**Corpus.** The three-page introductory PDF contains 1,475 extracted characters. The 21-page survey contains 109,718. The survey file already existed untracked in the workspace. The versioned public download was checked against its local SHA-256. Use these exact bytes for reproduction. [Survey PDF](https://arxiv.org/pdf/2312.10997v5) · [SHA-256 values, versions and individual measurements](benchmarks/current.json)

**Environment.** Intel Core i5-11400H @ 2.70 GHz, 16,888,967,168 bytes installed RAM, Windows build 26300, CPython 3.11.15. CPU embedding run with two Torch threads and one FAISS thread. Torch 2.10.0, FAISS CPU 1.14.2, sentence-transformers 5.5.1, langchain-community 0.4.2, PyMuPDF 1.27.2.3. The local MiniLM cache main revision was `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The application resolves the model by name, so future downloads can differ.

**Protocol.** Build in an empty temporary directory, construct a retriever, time a first query, then invoke the warmed retriever once per fixed query in recorded order. For each query also time a separate embedding call and a raw top-ten FAISS search of a precomputed vector. Stage timings are independent measurements. The timed retrieval call includes embedding, nearest-neighbor search, MMR and document lookup. It excludes index acquisition, HTTP and generation. Percentiles use NumPy's default linear interpolation. Single-machine sequential observations do not establish concurrent throughput.

| Warm measurement, ms | Min | Mean | Median | P95 | Max |
|---|---:|---:|---:|---:|---:|
| Original application, rebuilt 145 chunks | 11.67 | 15.36 | 14.26 | 22.42 | 34.75 |
| Final semantic retrieval, 146 chunks | 13.41 | 19.90 | 19.72 | 25.19 | 26.70 |
| Final query embedding, separate pass | 10.40 | 17.44 | 15.93 | 27.34 | 37.54 |
| Final raw FAISS search | 0.0515 | 0.0840 | 0.0727 | 0.1672 | 0.3207 |

The original whole-document splitter produced 2 + 143 chunks. Page-local splitting produced 3 + 143, averaging 907.25 characters. Final PDF parsing and splitting took 6.62 and 81.68 ms. Initial embedding and durable vector build took 8.77 s combined. Retriever construction then took 7.76 ms and the first query 49.84 ms with the model already resident. A separate warm batch embedding took 8.28 s, and adding its vectors to a new flat index took 0.164 ms. Network download and interpreter startup were outside these intervals. In a separate fresh process with 146 persisted vectors and cached weights, model and index acquisition took 3.59 s, the first query 28.49 ms and a repeat 10.14 ms. Run `python -m benchmarks.startup` to repeat. [Fresh-process timings](benchmarks/startup.json) The longer warm median in the final run precludes a claim that the ranking algorithm was sped up. [Baseline](benchmarks/baseline.json) · [Final run](benchmarks/current.json)

**Cache comparison.** On the identical final 146-vector corpus, five paired queries measured index acquisition plus retrieval. Alternating the order, the script cleared both process caches for one observation per query and primed them for the other. Medians were **141.62 ms with caches cleared and 13.67 ms with caches primed**. Both conditions used already-downloaded weights and the same SQLite/FAISS implementation. This measures repeated setup overhead, with only five pairs. [Protocol](benchmarks/cache.py) · [Paired observations](benchmarks/cache.json)

### Disposition of historical résumé claims

| Claim | Finding |
|---|---|
| 50 queries | Confirmed in the archived timing rows and both new runs. |
| 145 indexed chunks | Reproduced on a clean baseline. The historical script appended to a pre-existing index and omitted ntotal; its timed index size cannot be established from that run. Current count is 146. |
| 19 ms median, 27 ms P95 | Rounding the historical rows gives 19.05 and 26.62 ms. Exact timings did not repeat in the clean baseline. Cite a specific run and timing boundary. |
| all-MiniLM-L6-v2 | Confirmed by executable configuration, cached model load and real 384-dimensional output. |
| MMR k=4 | Confirmed. fetch_k=10, lambda=0.5. |
| Nine operational routes | Confirmed in the local ASGI integration run with all nine successful bodies. Docs/OpenAPI routes excluded. |

The ignored historical script also requested six batches of five questions. Its saved 30 rows have 30 distinct question strings, four options each and matching answer strings. That artifact cannot establish how many unsuccessful calls occurred elsewhere, or whether the answer keys are factually correct. [Historical query records](benchmarks/historical.json)

## Retrieval and generation quality

Ten manually specified question/passage labels cover both documents. Each label specifies a filename, page and normalized evidence substring before ranking. Every chunk containing that anchor on that page is relevant; each case yielded one such chunk. Evaluating the same top four against that set gives the following macro averages. Hit counts a query with any relevant return, precision divides relevant returns by four, recall divides them by the labeled set, and reciprocal rank uses the first relevant position or zero. Distinct pages is a diversity proxy.

| Retriever | Hit@4 | Precision@4 | Recall@4 | MRR@4 | Distinct pages per query |
|---|---:|---:|---:|---:|---:|
| Similarity | 0.80 | 0.20 | 0.80 | 0.683 | 3.4 |
| MMR | 0.80 | 0.20 | 0.80 | 0.700 | 4.0 |

Both missed the introductory guide's named language models and the survey figure comparing paradigms. Another passage with a valid explanation receives zero credit unless it matches the designated anchor. Only ten cases, six on the introductory guide; labels are repository-authored and incomplete for alternate evidence. Coverage here means retrieval of designated evidence. These metrics do not measure model answer accuracy. [Labels](benchmarks/passages.json) · [Scorer](benchmarks/quality.py) · [Per-question ranks](benchmarks/current.json)

**Live generation.** A synthetic one-page lesson stated two facts. The model correctly reported six weeks (3.73 s) and acknowledged missing tuition information (2.43 s); both responses referenced the expected page. The same fixture yielded one schema-valid five-question quiz (9.66 s) and one ten-card array (8.43 s). Inspection against the supplied text found repeated paraphrases and one subjective description of the course as relatively short. Every MCQ answer matched an option. The evaluator inspected saved responses against known text without a separate human panel or LLM judge. These examples support the exercised behavior, with no population-level success or hallucination rate. [Complete responses](benchmarks/provider.json)

A second fixture exercised public ASGI routes, actual upload and model calls. The answer correctly identified Friday (3.61 s), the quiz returned in 9.50 s, flashcards in 13.03 s and adaptive generation in 12.02 s. A submitted 2/5 produced 40% overall and weak-topic accuracy and selected Atlas for revision. All attempted calls in both live scripts are represented in the result files. [Responses](benchmarks/api.json)

## Reliability, security and data integrity

| Severity | Finding and action | Residual limitation |
|---|---|---|
| High | Request filenames previously selected server write paths and entire uploads were read at once. Content hashes now name archives; bytes stream through a temporary file, PDF type is parsed, and bounded extraction precedes indexing. | Multipart spooling occurs before the route. Add ingress limits, process isolation and quotas before untrusted shared use. Failed indexing can leave a recoverable archived PDF. |
| High | Previous backend and notebook enabled pickle deserialization. Final application persists numeric vectors and JSON metadata transactionally and builds FAISS in memory. Notebook code no longer loads pickle. Docker runs as UID 1000 with a user-owned data directory. | Legacy indexes require re-indexing original PDFs into a fresh index directory. Limit filesystem access to the service owner. |
| High for shared hosting | All routes share one corpus and learning history; callers can submit plausible but invented scores. | Open finding. Authentication, tenant filtering and server-side grading would be required for independent learners. |
| Medium | Repeated uploads inflated the corpus. Stable digest/page/text keys and SQLite primary-key uniqueness make upload retries idempotent for vectors. | Different bytes can represent equivalent editions. There is no deletion or replacement API. |
| Medium | Streamlit saved scores on later reruns and adaptive UI reported success on failed POST. Both forms now gate persistence on submission and inspect HTTP results. | A lost response after a committed POST can lead to a duplicate on a deliberate retry. No server-issued attempt ID. |
| Medium | Client scores and malformed generated arrays passed through. Pydantic checks text, counts, answer membership and range. Provider errors return a bounded message. | Stored legacy rows have nullable columns and no database CHECK constraints. Direct SQL bypasses API validation. |
| Medium | Synchronous PDF parsing and inference previously ran inside an async upload handler. Upload now runs in FastAPI's worker pool. Model and retriever reuse reduce repeat initialization. | Large documents consume memory, writer contention and cache rebuilds can delay requests. No load or multi-worker stress test. |
| Medium | Documents could influence prompts. System and user messages separate instructions from excerpts and explicitly request evidence-based abstention. | Prompt injection and unsupported facts remain possible. The provider receives question/topic and relevant text. |
| Medium | Missing timeouts and raw upstream responses could expose detail or stall the UI. Provider timeout/retry and HTTP client timeouts added. Unexpected SQLite errors get a generic response. | Timeouts can occur after work finishes. Logs and deployment credentials still require operational controls. |
| Low | DATA_DIR from .env previously failed to update derived paths. Settings now resolve paths after environment loading. Stable ordering resolves ties. Docker excludes scratch evidence, and devcontainer uses default browser protections. | The original spawn diagnostic measured 9.54 s, exceeding the old two-second wait. The UI now shares a process handle, serializes startup and waits up to 30 s for readiness. A real loopback smoke test rendered an online dashboard twice with one backend process. |

**Database.** `quiz_results(id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, score INTEGER, total INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)`. SQLite supplies UTC timestamp text. Each operation opens and closes a connection, writes commit explicitly, and close rolls back an uncommitted transaction on failure. Overall and topic accuracy use summed counts; the percentage is rounded to two decimals. The restart test read 66.67% from a second Python process. Existing application and notebook DBs contained two and five attempts respectively when inspected. Learning history is unpaginated; overall aggregation and attempt-list reads can observe different instants under concurrent writes. The vector DB has its own transaction, independent of the PDF filesystem archive. The cached index assumes append-only records; restart after an offline restore.

**Credentials and configuration.** The local credential file is ignored by Git and Docker. A local signature search and source inspection found no hardcoded OpenRouter key in tracked application files. This audit did not examine all past commits or every possible credential format. The learning code uses sqlite3 directly. Runtime manifests now declare application libraries; notebook tooling is separate. Several dependencies such as SQLAlchemy remain legitimate transitive dependencies. The Linux image build remains untested.

## Verification procedure

From a configured repository root run the README commands. `python -m unittest discover -s tests -v` discovered **17 tests**, all passed, zero failures, errors or skips; **4.380 s** under coverage after discovery. Coverage.py 7.17.5 recorded **498/680 executable statements (73.24%)** across src and Streamlit in the parent process. Branch coverage was not measured. The tests exercise corrupt/blank PDFs, limits, page splitting, deduplication, typed generation, provider failures, missing key/index, weighted analytics, restart and UI scoring. No pre-existing formal test suite was found. The ignored scratch spawn script is a manual diagnostic; the old evaluator mutates live storage and was inspected rather than run against user data. [Tests](tests/test_app.py) · [Coverage](benchmarks/coverage.json) ? [Test run](benchmarks/tests.json)

For a repeatable timing run place the exact PDFs in data/uploads, cache the model once and run `python -m benchmarks.retrieval benchmarks/repeated.json`. To reproduce the original code boundary, copy the benchmark directory and the two read-only input PDFs into a separate checkout of revision 10c5b84, use the same Python environment and invoke the command with `--baseline`. The measured baseline included the two pre-existing local source edits (PyMuPDF import fallback and a 1,000-token generation limit, outside the retrieval benchmark). For cache isolation use `python -m benchmarks.cache`. Live probes use `python -m benchmarks.api` and `python -m benchmarks.provider` with a configured key. The probe scripts write their named JSON files. All Python data stores used by verification are disposable. Coverage reproduction uses `python -m coverage run --source=src,streamlit_app -m unittest discover -s tests -v` followed by `python -m coverage json` with the optional coverage tool installed.

## Post-edit file inventory

| Files | Reason for change |
|---|---|
| README.md, TECHNICAL_AUDIT.md, RESUME_VERIFIED.md | Operational guide, evidence and limitations, role-specific claims and interview preparation |
| src/config.py, .env.example | Validated environment defaults, derived storage paths and tunable limits |
| src/main.py, src/models.py | Protected ingestion, HTTP error mapping, request validation and nine response contracts |
| src/pdf_loader.py, src/embeddings.py, src/vector_store.py | Per-page chunks, normalized cached embeddings, safe persistence, deduplication and FAISS cache |
| src/rag.py, src/study_items.py, src/quiz_generator.py, src/flashcard_generator.py | Provider configuration, grounding, source attribution and consistent schema validation |
| src/database.py, src/progress.py, src/adaptive_learning.py | Initialization failure handling, deterministic ordering, configurable threshold and historical selection |
| streamlit_app.py | HTTP timeouts, bounded local auto-start targeting, form submission and score-save error handling |
| notebooks/rag_pipeline.ipynb, notebooks/quiz_flashcards.ipynb | Keep exploratory indexing in memory and read active study documents through the application store |
| Dockerfile, .dockerignore, .devcontainer/devcontainer.json, .gitignore | Runtime permissions, build context, browser protections and local data exclusions |
| pyproject.toml, uv.lock, requirements.txt | Declare direct runtime packages and regenerate consistent platform-aware pins |
| tests/test_app.py, benchmarks/tests.json, benchmarks/coverage.json | Deterministic regression tests and measured statement coverage |
| benchmarks/queries.json, benchmarks/historical.json, benchmarks/baseline.json | Fixed original queries, archived original observations, and clean original-code rerun |
| benchmarks/retrieval.py, benchmarks/passages.json, benchmarks/quality.py, benchmarks/current.json | Timings, page/passage labels, retrieval scoring and full results |
| benchmarks/cache.py, benchmarks/cache.json, benchmarks/startup.py, benchmarks/startup.json | Controlled same-index cache comparison, five paired timings and fresh-process startup |
| benchmarks/provider.py, benchmarks/provider.json, benchmarks/api.py, benchmarks/api.json | Synthetic live generation and nine-route ASGI verification with complete responses |

Ignored scratch files hold coverage tooling, raw logs and coverage databases. The pre-existing untracked survey PDF is an input. No commit, push or deployment was made.

## Remaining work by priority

1. Before sharing an instance, scope documents and history to authenticated learners, enforce access on retrieval and grading, and add durable attempt IDs.
2. Expand labels across document types, tables, ambiguous questions and unanswerable questions; collect independent human relevance and factuality judgments. Evaluate semantic duplicates in study material.
3. Measure parallel ingestion, query load, memory use and large histories before choosing a new database or approximate vector index. Add explicit schema/model revisioning for long-lived indexes.
4. Verify the actual Docker build and hosted backend, test responsive layouts on devices, and exercise recovery from provider interruptions and storage restores. No claim of deployment uptime, broad document capacity or learning-outcome improvement follows from this audit.
