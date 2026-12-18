# CrewAI Frameworks

Multi-agent AI projects built with [CrewAI](https://www.crewai.com/).

## Projects

### [Customer Support System](customer_support_system/)

An AI-powered customer support system with three specialized agents:

1. **Knowledge Base Agent (RAG):** answers from the company's documents using OpenAI embeddings and a FAISS vector store.
2. **Web Research Agent:** when the knowledge base has no answer, searches the web, scrapes the most relevant pages and writes a sourced reply.
3. **Records Agent:** classifies every ticket (category, priority, status) and logs it to an **Excel** or **Google Sheet**.

Questions about a customer's own order or account are never sent to the web; they are escalated to a human. The project includes a command-line interface, a Streamlit chat UI and a unit-test suite.

**Tech:** CrewAI · OpenAI (`gpt-4o-mini`, `text-embedding-3-small`) · LangChain + FAISS · Requests + BeautifulSoup · openpyxl / gspread · Streamlit · pytest

**Quick start:**

```bash
cd customer_support_system
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env, then add OPENAI_API_KEY
streamlit run app.py
```

See the [project README](customer_support_system/README.md) for the architecture, configuration, Google Sheets setup and troubleshooting.

## Repository layout

```
CrewAI_Frameworks/
├── README.md
└── customer_support_system/   # 3-agent customer support system (RAG + web + sheet logging)
```
