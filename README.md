# RAGbuddy

An AI assistant that answers questions over **your own documents**. Users ask in
plain English and get grounded answers — with page-level references back to the
source material — drawn from a knowledge base you build from FAQs, tables,
schedules, policies, and long-form PDFs.

It is a [FastAPI](https://fastapi.tiangolo.com/) web app that speaks the OpenAI
HTTP protocol but is designed to run against a **self-hosted, open-weight LLM**
(e.g. Llama 3.3 70B / Qwen 2.5 72B served with vLLM), so your data never leaves
your own infrastructure.

---

## How it works

RAGbuddy uses a **true RAG** approach: rather than keyword-matching, it gathers
all available context for the topic and lets the LLM find the relevant
information and cite it.

Documents enter the knowledge base through one of two ingest paths:

|                  | **Path A — Structured** | **Path B — DocTree** |
| ---------------- | ----------------------- | -------------------- |
| **Script**       | `scripts/convert_to_json.py` | `scripts/generate_trees.py` |
| **Input**        | Word / Excel | Long PDFs |
| **Output**       | `data/<name>.json` | `data/<name>_tree.json` |
| **Best for**     | FAQs, tables, schedules, policies | Manuals, reports, long-form documents |
| **At query time**| Loaded as context on every query | Searched, then quoted page-by-page |

At request time, `app/services/query_router.py` assembles the relevant context
and calls the model through `app/services/openai_service.py`.

### Project layout

```
app/
  main.py                 FastAPI app & HTTP routes
  models/                 Pydantic request/response + conversation models
  services/
    query_router.py       RAG orchestration — gathers context, calls the LLM
    openai_service.py     OpenAI-compatible client (points at your vLLM endpoint)
    faq_handler.py        Predefined questions / FAQ lookup
    json_handler.py       Loads structured knowledge (tables, schedules, ...)
    labmanual_handler.py  DocTree search over long-form PDFs
    session_manager.py    In-memory, time-limited chat sessions
DocTree/                  PDF -> hierarchical "doc tree" index builder
scripts/
  convert_to_json.py      Path A: docx/xlsx  -> data/*.json
  generate_trees.py       Path B: PDFs       -> data/*_tree.json
  report_conversations.py Usage reporting over logged conversations
  test_chatbot.py         Smoke / regression tests
  start_server.sh         Convenience launcher (conda + optional ngrok)
static/ , templates/      Web chat UI
```

---

## Setup

### 1. Requirements

- Python 3.10+
- An OpenAI-compatible inference endpoint (e.g. [vLLM](https://docs.vllm.ai/)
  serving an instruction-tuned model). Any OpenAI-compatible API works.

### 2. Install

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure

Copy the example environment file and point it at your model endpoint:

```bash
cp .env.example .env
```

Key variables (see `.env.example` for full notes):

| Variable | Purpose |
|----------|---------|
| `LLM_BASE_URL` | Base URL of your OpenAI-compatible endpoint, e.g. `http://localhost:8000/v1` |
| `LLM_API_KEY` | Bearer token for the endpoint (`EMPTY` for an unauthenticated vLLM) |
| `LLM_MODEL` | Main answer model |
| `LLM_MODEL_FAST` | Lighter model for DocTree indexing / section picking |

### 4. Build the knowledge base

Add your source materials under `source_documents/`, then run the ingest scripts:

```bash
# Structured docs (FAQs, tables, schedules) -> data/*.json
python scripts/convert_to_json.py \
    --input  "source_documents/faq.docx" \
    --kind   faq

# Long PDFs (manuals, reports) -> data/*_tree.json
python scripts/generate_trees.py
```

---

## Running

```bash
# Directly
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# Or via the helper (activates a conda env, optional ngrok tunnel)
./scripts/start_server.sh
```

Then open <http://localhost:8000>.

### Main API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/` | Chat web interface |
| `GET`  | `/api/courses` | List available topics |
| `POST` | `/api/session/start` | Start a session |
| `POST` | `/api/chat` | Send a message, get an answer + reference |
| `GET`  | `/api/faq/{course}` | Predefined questions for a topic |
| `GET`  | `/download/{course}/lab_manual` | Download a source PDF |

---

## Testing

```bash
python scripts/test_chatbot.py
```

---

## Notes

- Sessions are in-memory and time-limited; they are not persisted across restarts.
- `data/`, `source_documents/`, `conversations/`, and `logs/` are git-ignored so
  your content and runtime output never get committed — only the `.gitkeep`
  placeholders are tracked.

---

## License

Released under the [MIT License](LICENSE).
