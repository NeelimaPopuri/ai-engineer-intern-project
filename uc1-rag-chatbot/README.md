# Use Case 1: Regulatory change navigator

A retrieval-augmented chatbot that answers EU sustainability reporting questions from a controlled library of public sources, with citations and date-aware answers.

**Stack as built:** Python 3.12, FastAPI, SQLAlchemy with Alembic (SQLite locally, PostgreSQL by changing `DATABASE_URL`), Gemini for chat and embeddings, local vector search (switchable to hybrid with `SEARCH_BACKEND`), React (Vite), Tailwind CSS, Lucide icons. The Azure stack in the program brief is the design target; see the deviation in the [solution design](docs/solution-design.md).

**Status:** working end to end on vector search. 85 backend tests pass. The first full 40-question run scored 36 correct (90%); a clean rerun is pending the embedding quota reset. Reranking (step 7) was added after that run and has not been evaluated yet.

## How the project is organised: it follows the pipeline

The folders and file names follow the RAG pipeline, so you can read the code in the order the data flows. Every file starts with a **STEP / WHAT / WHY** note.

```
PART 1: GET THE FILES READY (run once)            backend/app/prepare/  +  scripts/
  1 Load    -> 2 Chunk    -> 3 Embed     -> 4 Store
  step1_load   step2_chunk   step3_embed    database tables (models.py), or Pinecone

PART 2: ANSWER A QUESTION (every time)            backend/app/answering/
  5 Embed question -> 6 Retrieve -> 7 Rerank -> 8 Augment -> 9 Generate -> 10 Check
  (reuses step3)     step6_*        step7_*      step8_*       step9_*       step8_*
```

| Step | What happens | Why we need it | File |
|---|---|---|---|
| 1 Load | Bring each document version in, with its start date | The AI can only use files it has; rules change over time | `prepare/step1_load.py`, `scripts/1_collect_sources.py`, `scripts/2_load_and_chunk.py` |
| 2 Chunk | Cut documents into small pieces at their headings | Small pieces are easy to find and cite | `prepare/step2_chunk.py` |
| 3 Embed | Turn each piece's meaning into numbers | Computers compare numbers, not meaning | `prepare/step3_embed.py`, `scripts/3_embed_and_store.py` |
| 4 Store | Keep the numbers in a database (or Pinecone) | So search is fast and repeatable | `models.py`, `scripts/4_sync_pinecone_optional.py` |
| 5 Embed question | Turn the question into numbers the same way | So it can be compared with the pieces | inside step 6, using `prepare/step3_embed.py` |
| 6 Retrieve | Find the pieces closest in meaning, valid on the chosen date | The AI should see only the few pages that matter | `answering/step6_retrieve.py`, `step6_retrieve_pinecone.py`, `date_rule.py` |
| 7 Rerank | Re-sort the pieces, best first, keep the top 6 of 12 | Retrieval is rough; this puts the strongest evidence first | `answering/step7_rerank.py` |
| 8 Augment | Staple the pieces to the question in one prompt | The AI never read our files | `answering/step8_augment_and_check.py` |
| 9 Generate | The chat model writes the answer from the prompt | Turns the pages into a readable answer | `answering/step9_generate.py` |
| 10 Check | Refuse when evidence is weak; reject bad citations | Never trust a model's citations blindly | `answering/step8_augment_and_check.py` |

`app/main.py` (the API), `config.py` (settings), `db.py` and `models.py` (database) are shared by both parts and stay at the top of `backend/app/`. `scripts/5_evaluate.py` scores the whole pipeline against 40 test questions.

## Documents

- [Problem statement](docs/problem-statement.md)
- [Database design](docs/database-design.md)
- [Solution design](docs/solution-design.md)
- [Architecture walkthrough](docs/architecture-walkthrough.md) (a speaking guide: every step, the options, and why we chose what we chose)
- [Cost estimate](docs/cost-estimate.md)
- [Evaluation results](docs/evaluation-results.md)
- [Model comparison](docs/model-comparison.md)
- [Status report](docs/status-report.md)
- [Pinecone setup](docs/pinecone-setup.md) (optional vector store)

## Run it

Copy `.env.example` to `.env` and fill in `GEMINI_API_KEY` and `APP_API_KEY`. Then, from this folder:

```bash
# backend (first time: create the venv and install requirements.txt and requirements-dev.txt)
cd backend
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe ../scripts/2_load_and_chunk.py
.venv/Scripts/python.exe ../scripts/3_embed_and_store.py     # optional, limited by the free-tier daily quota
.venv/Scripts/python.exe -m uvicorn app.main:app --port 8001
```

```bash
# frontend, in a second terminal (first time: npm ci)
cd frontend
npm run dev
```

Open the address Vite prints (port 5174, or the next free one).

Other commands, from `backend`:

```bash
.venv/Scripts/python.exe -m pytest                       # unit tests, no real model calls
.venv/Scripts/python.exe ../scripts/5_evaluate.py          # evaluation questions, calls Gemini
.venv/Scripts/python.exe ../scripts/1_collect_sources.py   # re-download the source library
```

## Next steps

1. Confirm the scenario against the UC1 brief.
2. Get Azure access and issued keys, then swap in Azure AI Search and Azure OpenAI.
3. Rerun the evaluation with 40 questions after the embedding quota resets.
4. Compare a Claude or Azure OpenAI model once keys are available.
