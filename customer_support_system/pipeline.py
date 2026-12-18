"""Orchestrates the three agents: KB (RAG) -> Web fallback -> Sheet logging.

The runner is injected so the routing logic can be unit-tested without an LLM.
"""

from __future__ import annotations

import logging
import re
from typing import Protocol

from models import AgentAnswer, ResolvedBy, Ticket
from sheet_logger import SheetLogError, SheetLogger

log = logging.getLogger(__name__)

MAX_QUERY_CHARS = 2000

ESCALATION_MESSAGE = (
    "Thank you for reaching out. I couldn't find a reliable answer to your question right now, "
    "so I've passed it to our support team. A team member will get back to you within "
    "24 hours on working days."
)

HANDOFF_NOTE = (
    "\n\nSince your question is about your own order or account, I've also forwarded it "
    "to our support team so they can check your details and follow up within 24 hours."
)

# Safety net for the LLM's needs_account_data flag: an explicit order/invoice/tracking
# reference such as "#48213", "order 48213" or "tracking no: 1Z999" always means
# customer-specific data.
ACCOUNT_REFERENCE = re.compile(
    r"#\s?\d{3,}"
    r"|\b(order|tracking|invoice|transaction|refund|ticket)\s*(no\.?|number|id)?\s*[:#]?\s*\w*\d{4,}",
    re.IGNORECASE,
)


class AgentRunner(Protocol):
    def answer_from_kb(self, query: str) -> AgentAnswer: ...

    def answer_from_web(self, query: str) -> AgentAnswer: ...

    def log_ticket(self, ticket: Ticket, sheet: SheetLogger) -> None: ...


class SupportPipeline:
    def __init__(self, runner: AgentRunner, sheet: SheetLogger) -> None:
        self.runner = runner
        self.sheet = sheet

    def handle(self, query: str) -> Ticket:
        query = " ".join(query.split())
        if not query:
            raise ValueError("Query must not be empty.")
        if len(query) > MAX_QUERY_CHARS:
            raise ValueError(f"Query is too long (max {MAX_QUERY_CHARS} characters).")

        ticket = self._answer(query)
        self._log(ticket)
        return ticket

    # ---------- Agents 1 and 2 ----------

    def _answer(self, query: str) -> Ticket:
        kb = self._safe_call("Agent 1 (knowledge base)", self.runner.answer_from_kb, query)
        # Customer-specific questions (an order's status, a refund...) must never go to
        # the web: no public page knows them, and the LLM would invent an answer.
        needs_human = kb.needs_account_data or bool(ACCOUNT_REFERENCE.search(query))

        if kb.found and kb.answer.strip():
            response = kb.answer.strip() + (HANDOFF_NOTE if needs_human else "")
            return Ticket(
                query, response, ResolvedBy.KNOWLEDGE_BASE, kb.sources, needs_human=needs_human
            )
        if needs_human:
            log.info("Query needs customer account data; escalating without web search.")
            return Ticket(query, ESCALATION_MESSAGE, ResolvedBy.NONE, needs_human=True)

        log.info("Knowledge base had no answer; falling back to web research.")
        web = self._safe_call("Agent 2 (web research)", self.runner.answer_from_web, query)
        if web.needs_account_data:
            return Ticket(query, ESCALATION_MESSAGE, ResolvedBy.NONE, needs_human=True)
        if web.found and web.answer.strip():
            return Ticket(query, web.answer.strip(), ResolvedBy.WEB_SEARCH, web.sources)

        return Ticket(query, ESCALATION_MESSAGE, ResolvedBy.NONE)

    @staticmethod
    def _safe_call(name: str, fn, query: str) -> AgentAnswer:
        """One agent failing (API error, timeout) must not crash the whole request."""
        try:
            return fn(query)
        except Exception:
            log.exception("%s failed; continuing to the next step.", name)
            return AgentAnswer(found=False, answer="", sources=[])

    # ---------- Agent 3 ----------

    def _log(self, ticket: Ticket) -> None:
        try:
            self.runner.log_ticket(ticket, self.sheet)
        except Exception:
            log.exception("Agent 3 (records) failed.")

        if ticket.logged:
            return

        # Guarantee every query is recorded even if the agent did not call its tool.
        log.warning("Agent 3 did not log ticket %s; writing it directly.", ticket.ticket_id)
        ticket.status = ticket.default_status()
        try:
            self.sheet.append(ticket)
            ticket.logged = True
            ticket.log_message = f"Logged to {self.sheet.location} (fallback)"
        except SheetLogError as exc:
            ticket.log_message = f"NOT LOGGED: {exc}"
            log.error(ticket.log_message)


def build_pipeline(settings=None) -> SupportPipeline:
    """Wire up the real components (needs OPENAI_API_KEY)."""
    from agents import CrewAgentRunner
    from config import Settings
    from rag import KnowledgeBase
    from sheet_logger import create_sheet_logger

    settings = settings or Settings.from_env()
    settings.validate()
    kb = KnowledgeBase(
        settings.knowledge_base_dir,
        settings.vector_store_dir,
        settings.embedding_model,
        settings.chunk_size,
        settings.chunk_overlap,
    ).load_or_build()
    return SupportPipeline(CrewAgentRunner(settings, kb), create_sheet_logger(settings))
