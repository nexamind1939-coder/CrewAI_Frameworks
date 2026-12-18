"""Routing tests for the 3-agent pipeline, using a fake runner (no LLM calls)."""

import pytest

from models import AgentAnswer, Category, Priority, ResolvedBy, Status
from pipeline import ESCALATION_MESSAGE, SupportPipeline
from sheet_logger import SheetLogError


class FakeSheet:
    location = "fake-sheet"

    def __init__(self, fail=False):
        self.rows, self.fail = [], fail

    def append(self, ticket):
        if self.fail:
            raise SheetLogError("sheet is locked")
        self.rows.append(ticket.to_row())


class FakeRunner:
    def __init__(self, kb=None, web=None, agent3_logs=True, kb_error=False):
        self.kb = kb or AgentAnswer(found=False, answer="")
        self.web = web or AgentAnswer(found=False, answer="")
        self.agent3_logs, self.kb_error = agent3_logs, kb_error
        self.calls = []

    def answer_from_kb(self, query):
        self.calls.append("kb")
        if self.kb_error:
            raise TimeoutError("LLM timeout")
        return self.kb

    def answer_from_web(self, query):
        self.calls.append("web")
        return self.web

    def log_ticket(self, ticket, sheet):
        self.calls.append("log")
        if self.agent3_logs:
            ticket.category, ticket.priority, ticket.status = (
                Category.RETURNS, Priority.LOW, Status.RESOLVED)
            sheet.append(ticket)
            ticket.logged = True


def test_kb_answer_skips_web():
    runner = FakeRunner(kb=AgentAnswer(found=True, answer="7 days.", sources=["returns.md"]))
    sheet = FakeSheet()
    ticket = SupportPipeline(runner, sheet).handle("Return window?")
    assert runner.calls == ["kb", "log"]
    assert ticket.resolved_by is ResolvedBy.KNOWLEDGE_BASE
    assert ticket.response == "7 days." and ticket.sources == ["returns.md"]
    assert len(sheet.rows) == 1 and sheet.rows[0][3] == Category.RETURNS.value


def test_falls_back_to_web_when_kb_has_no_answer():
    runner = FakeRunner(web=AgentAnswer(found=True, answer="Use a suede brush.",
                                        sources=["https://example.com"]))
    ticket = SupportPipeline(runner, FakeSheet()).handle("How to clean suede?")
    assert runner.calls == ["kb", "web", "log"]
    assert ticket.resolved_by is ResolvedBy.WEB_SEARCH


def test_found_true_with_empty_answer_is_not_trusted():
    runner = FakeRunner(kb=AgentAnswer(found=True, answer="  "))
    SupportPipeline(runner, FakeSheet()).handle("question")
    assert "web" in runner.calls


def test_escalates_when_both_agents_fail():
    ticket = SupportPipeline(FakeRunner(), FakeSheet()).handle("Where is order 123?")
    assert ticket.resolved_by is ResolvedBy.NONE
    assert ticket.response == ESCALATION_MESSAGE


def test_kb_exception_does_not_crash_request():
    runner = FakeRunner(kb_error=True, web=AgentAnswer(found=True, answer="ok"))
    ticket = SupportPipeline(runner, FakeSheet()).handle("question")
    assert ticket.resolved_by is ResolvedBy.WEB_SEARCH


def test_fallback_logging_when_agent3_does_not_log():
    sheet = FakeSheet()
    ticket = SupportPipeline(FakeRunner(agent3_logs=False), sheet).handle("question")
    assert ticket.logged and len(sheet.rows) == 1
    assert ticket.status is Status.ESCALATED  # nothing answered it
    assert "fallback" in ticket.log_message


def test_sheet_failure_is_reported_not_raised():
    ticket = SupportPipeline(FakeRunner(agent3_logs=False), FakeSheet(fail=True)).handle("q")
    assert not ticket.logged and "NOT LOGGED" in ticket.log_message


@pytest.mark.parametrize("bad", ["", "   ", "x" * 2001])
def test_rejects_invalid_queries(bad):
    with pytest.raises(ValueError):
        SupportPipeline(FakeRunner(), FakeSheet()).handle(bad)


# ---------- customer-specific questions must never reach the web ----------

from pipeline import ACCOUNT_REFERENCE, HANDOFF_NOTE  # noqa: E402


@pytest.mark.parametrize("query", [
    "Where is my order #48213?", "order 48213 not here", "Tracking no: 1Z9994567",
    "refund id 99887 still pending",
])
def test_account_reference_regex_matches(query):
    assert ACCOUNT_REFERENCE.search(query)


@pytest.mark.parametrize("query", [
    "What is your return policy?", "Do you ship orders over $50 for free?",
    "Can I order 2 pairs?",
])
def test_account_reference_regex_ignores_general_questions(query):
    assert not ACCOUNT_REFERENCE.search(query)


def test_order_number_escalates_without_web():
    runner = FakeRunner(web=AgentAnswer(found=True, answer="Your order was delivered."))
    ticket = SupportPipeline(runner, FakeSheet()).handle("Where is my order #48213?")
    assert "web" not in runner.calls
    assert ticket.needs_human and ticket.response == ESCALATION_MESSAGE


def test_agent1_flag_escalates_without_web():
    runner = FakeRunner(kb=AgentAnswer(found=False, answer="", needs_account_data=True))
    ticket = SupportPipeline(runner, FakeSheet()).handle("I was charged twice")
    assert "web" not in runner.calls and ticket.needs_human


def test_kb_guidance_plus_handoff_for_account_question():
    runner = FakeRunner(kb=AgentAnswer(found=True, answer="Track it under My Account.",
                                       needs_account_data=True), agent3_logs=False)
    ticket = SupportPipeline(runner, FakeSheet()).handle("where is my order")
    assert ticket.resolved_by is ResolvedBy.KNOWLEDGE_BASE
    assert ticket.response.endswith(HANDOFF_NOTE)
    assert ticket.status is Status.ESCALATED  # fallback status respects needs_human


def test_web_agent_flag_escalates():
    runner = FakeRunner(web=AgentAnswer(found=True, answer="made up", needs_account_data=True))
    ticket = SupportPipeline(runner, FakeSheet()).handle("why was I charged extra")
    assert ticket.resolved_by is ResolvedBy.NONE and ticket.needs_human
