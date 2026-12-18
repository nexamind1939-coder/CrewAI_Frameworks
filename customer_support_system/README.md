# Intelligent Multi-Agent Customer Support Automation

A customer support system built with **CrewAI**. Three specialized agents answer customer questions and record every interaction in a spreadsheet:

| Agent | Role | Tools |
|---|---|---|
| **Agent 1 – Knowledge Base Specialist** | Answers from the company's own documents using RAG (OpenAI embeddings + FAISS) | `search_knowledge_base` |
| **Agent 2 – Web Research Specialist** | Runs only if Agent 1 can't answer. It searches the web, scrapes the best pages and writes a reply | `web_search`, `scrape_webpage` |
| **Agent 3 – Support Records Officer** | Classifies each ticket (category, priority, status) and writes it to **Excel** or **Google Sheets** | `update_support_sheet` |

The sample knowledge base describes **StepStyle**, a fictional store that sells shoes, bags and belts. Replace the files in `knowledge_base/` with your own documents to use the system for another business.

## How it works

```mermaid
flowchart LR
    Q[Customer query] --> A1[Agent 1: RAG over knowledge_base/]
    A1 -- found --> R[Response]
    A1 -- "customer's own order/account" --> E[Escalate to human]
    A1 -- not found --> A2[Agent 2: web search + scraping]
    A2 -- found --> R
    A2 -- not found --> E
    E --> R
    R --> A3[Agent 3: classify + log]
    A3 --> S[(Excel / Google Sheet)]
```

### Design decisions
- **Routing happens in Python, not by an LLM manager** (`pipeline.py`). The rule "knowledge base first, web only as a fallback" always holds, and the routing can be unit-tested.
- **Structured output.** Agents 1 and 2 return a Pydantic `AgentAnswer(found, answer, sources, needs_account_data)`, so routing decisions read booleans instead of matching text.
- **Grounding.** The RAG tool drops chunks below a cosine-similarity threshold (`RAG_MIN_RELEVANCE`, default 0.25) and returns `NO_RELEVANT_DOCUMENTS` when nothing matches. Agent 1 is told not to use outside knowledge, and Agent 2 is told never to invent company policies.
- **No invented order details.** Questions about a customer's own order, payment or account never go to the web. Agent 1 sets a `needs_account_data` flag, and a pattern check for order numbers (such as `#48213`) backs it up. These tickets are escalated to a human. If the documents hold general guidance (for example, how to track an order), the reply includes it plus a hand-off note.
- **Every query is logged.** Agent 3's tool is bound to the ticket, so the query and response are written word for word; the agent only chooses category, priority and status, and invalid values are rejected. If the agent fails or never calls its tool, the pipeline writes the row itself.
- **Fault tolerance.** An agent that errors (API error, timeout) counts as "not found" and the next step runs, so a failure doesn't crash the request.
- **Security.** Secrets live in `.env`, which git ignores. Customer text is protected against spreadsheet formula injection. The scraper accepts only http(s) URLs and HTML pages, and Agent 2 is told to ignore any instructions inside scraped pages. CrewAI tracing is turned off, so run data isn't uploaded to CrewAI's cloud.
- **Performance.** The FAISS index is cached in `vector_store/` and rebuilt only when a knowledge-base file changes.

## Project layout

```
customer_support_system/
├── main.py            # CLI (interactive or one-shot)
├── app.py             # Streamlit chat UI
├── pipeline.py        # Orchestration: KB -> Web -> Log, with fallbacks
├── agents.py          # The 3 CrewAI agents, their tasks and tools
├── rag.py             # Knowledge base: load, chunk, embed, cache, search
├── web_tools.py       # Web search (Serper or DuckDuckGo) + page scraping
├── sheet_logger.py    # Excel and Google Sheets backends
├── models.py          # Ticket, AgentAnswer, enums, sheet columns
├── config.py          # All settings, read from .env
├── knowledge_base/    # Company documents (.md / .txt) – add your own here
└── tests/             # Unit tests (no API key needed)
```

## Setup

Requires **Python 3.10–3.13** (some dependencies, such as `faiss-cpu`, may not have builds for newer versions yet).

```bash
cd customer_support_system
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Put your `OPENAI_API_KEY` in `.env`. Everything else is optional.

### Configuration

All settings are read from `.env` (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | – (required) | LLM and embeddings |
| `COMPANY_NAME` | `StepStyle` | Name the agents use in replies |
| `LLM_MODEL` | `gpt-4o-mini` | Model for all three agents |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Model for the RAG index |
| `SERPER_API_KEY` | empty | If set, Agent 2 uses Google results via [Serper](https://serper.dev); otherwise it scrapes DuckDuckGo (no key needed) |
| `SHEET_BACKEND` | `excel` | `excel` or `google` |
| `EXCEL_PATH` | `support_log.xlsx` | Excel log file |
| `GOOGLE_SHEET_ID`, `GOOGLE_WORKSHEET`, `GOOGLE_CREDENTIALS_FILE` | – | Google Sheets settings (see below) |
| `RAG_TOP_K` | `4` | Passages retrieved per search |
| `RAG_MIN_RELEVANCE` | `0.25` | Minimum cosine similarity for a passage to count |
| `CREW_VERBOSE` | `false` | Print each agent's reasoning to the console |

### Using Google Sheets instead of Excel
1. In Google Cloud Console, create a project, enable the **Google Sheets API** and **Google Drive API**, then create a **Service Account** and download its JSON key as `service_account.json` in this folder (it is git-ignored).
2. Create a Google Sheet and **share it with the service account's email** (Editor).
3. In `.env`, set `SHEET_BACKEND=google` and set `GOOGLE_SHEET_ID` to the long ID in the sheet's URL.

### Using your own knowledge base
Put `.md` or `.txt` files in `knowledge_base/` (subfolders are fine). The index rebuilds automatically on the next start when any file is added, changed or removed.

## Run

```bash
python main.py                                   # interactive CLI
python main.py "What is your return policy?"     # single question
streamlit run app.py                             # web chat UI at http://localhost:8501
pytest -q                                        # unit tests
```

Example CLI output:

```
======================================================================
Ticket     : TKT-20261218-0955AC
Answered by: Agent 1 - Knowledge Base (RAG)
Status     : Resolved  |  Category: Returns & Refunds  |  Priority: Low
Sources    : returns_refunds.md
Sheet      : Logged to ...\customer_support_system\support_log.xlsx
----------------------------------------------------------------------
Returns are allowed within 7 days of delivery (or purchase, for in-store
purchases). Items must be unused, in original packaging, with all tags
attached. ...
======================================================================
```

### Try these questions
| Question | Expected path |
|---|---|
| What is your return policy? | Agent 1 (`returns_refunds.md`) → Resolved |
| Do you offer free shipping? | Agent 1 (`shipping_delivery.md`) → Resolved |
| How do I clean suede shoes? | Agent 1 finds nothing → Agent 2 (web) → Resolved |
| Where is my order #48213? I'm upset. | Agent 1 gives tracking guidance + hand-off note, no web search → Escalated to Human, High |
| I was charged twice for my last purchase | Needs account data, no web search → Escalated to Human, High |

## Sheet columns
`Ticket ID | Timestamp | Customer Query | Category | Priority | Response | Resolved By | Status | Sources`

- **Status:** `Resolved`, `Partially Resolved`, `Escalated to Human`
- **Category:** `Orders & Payments`, `Shipping & Delivery`, `Returns & Refunds`, `Product Information`, `Account`, `General`, `Other`
- **Priority:** `Low`, `Medium`, `High`

## Tests

The 35 unit tests run without an API key. They cover:
- routing (KB → web → escalation), including agent failures and invalid queries
- the account-data guard, so order questions never reach the web
- Excel logging, header creation and formula-injection protection
- DuckDuckGo result parsing, page-text extraction and URL validation
- the FAISS distance-to-similarity conversion

## Troubleshooting

| Problem | Fix |
|---|---|
| `Configuration error: OPENAI_API_KEY is not set` | Add the key to `.env` in this folder |
| `Cannot write support_log.xlsx. Close it in Excel` | Excel locks open files; close it and ask again (the reply still shows, only the log row is missing) |
| Agent 2 often finds nothing | DuckDuckGo may rate-limit scraping; add a free `SERPER_API_KEY`. Some sites block scrapers (HTTP 403); the agent then tries the next result |
| Too many questions go to the web, or the KB answers off-topic | Tune `RAG_MIN_RELEVANCE` (lower = more KB passages, higher = stricter) |
| `pip install` fails on `faiss-cpu` | Use Python 3.10–3.13 for the virtual environment |
| Google Sheets: `PermissionError` / `SpreadsheetNotFound` | Share the sheet with the service account email and check `GOOGLE_SHEET_ID` |
