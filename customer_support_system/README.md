# Intelligent Multi-Agent Customer Support Automation

A customer support system built with **CrewAI**. Three specialized agents answer customer questions and record every interaction in a spreadsheet:

| Agent | Role | Tools |
|---|---|---|
| **Agent 1 – Knowledge Base Specialist** | Answers from the company's own documents using RAG (OpenAI embeddings + FAISS) | `search_knowledge_base` |
| **Agent 2 – Web Research Specialist** | Runs only if Agent 1 can't answer. It searches the web, scrapes the best pages and writes a reply | `web_search`, `scrape_webpage` |
| **Agent 3 – Support Records Officer** | Classifies each ticket (category, priority, status) and writes it to **Excel** or **Google Sheets** | `update_support_sheet` |

## How it works

```mermaid
flowchart LR
    Q[Customer query] --> A1[Agent 1: RAG over knowledge_base/]
    A1 -- found --> R[Response]
    A1 -- not found --> A2[Agent 2: web search + scraping]
    A2 -- found --> R
    A2 -- not found --> E[Escalation message]
    E --> R
    R --> A3[Agent 3: classify + log]
    A3 --> S[(Excel / Google Sheet)]
```

Design decisions:
- **Routing happens in Python, not by an LLM manager** (`pipeline.py`). The rule "knowledge base first, web only as a fallback" always holds, and the routing can be unit-tested.
- **Structured output.** Agents 1 and 2 return a Pydantic `AgentAnswer(found, answer, sources)`, so the fallback decision reads a boolean instead of matching text.
- **Grounding.** The RAG tool drops chunks below a cosine-similarity threshold (`RAG_MIN_RELEVANCE`, default 0.25) and returns `NO_RELEVANT_DOCUMENTS` when nothing matches. Agent 1 is told not to use outside knowledge, and Agent 2 is told never to invent company policies or order details.
- **No invented order details.** Questions about a customer's own order, payment or account never go to the web. Agent 1 sets a `needs_account_data` flag, and a pattern check for order numbers (such as `#48213`) backs it up. These tickets are escalated to a human.
- **Every query is logged.** Agent 3's tool is bound to the ticket, so the query and response are written word for word. If the agent fails or never calls its tool, the pipeline writes the row itself.
- **Fault tolerance.** An agent that errors (API error, timeout) counts as "not found" and the next step runs, so a failure doesn't crash the request.
- **Security.** Secrets live in `.env`, which git ignores. Customer text is protected against spreadsheet formula injection. The scraper accepts only http(s) URLs and HTML pages, and Agent 2 is told to ignore any instructions inside scraped pages.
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

```bash
cd customer_support_system
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Put your `OPENAI_API_KEY` in `.env`. Everything else is optional:
- `SERPER_API_KEY` makes Agent 2 use Google results through Serper. Without it, Agent 2 scrapes DuckDuckGo, which needs no key.
- `SHEET_BACKEND=excel` (the default) writes to `support_log.xlsx`.

### Using Google Sheets instead of Excel
1. In Google Cloud Console, create a project, enable the **Google Sheets API** and **Google Drive API**, then create a **Service Account** and download its JSON key as `service_account.json` in this folder.
2. Create a Google Sheet and **share it with the service account's email** (Editor).
3. In `.env`, set `SHEET_BACKEND=google` and set `GOOGLE_SHEET_ID` to the long ID in the sheet's URL.

## Run

```bash
python main.py                                   # interactive CLI
python main.py "What is your return policy?"     # single question
streamlit run app.py                             # web chat UI
pytest -q                                        # unit tests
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

Status values: `Resolved`, `Partially Resolved`, `Escalated to Human`.
