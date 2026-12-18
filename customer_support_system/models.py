"""Data models shared by the agents, the pipeline and the sheet logger."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ResolvedBy(str, Enum):
    KNOWLEDGE_BASE = "Agent 1 - Knowledge Base (RAG)"
    WEB_SEARCH = "Agent 2 - Web Research"
    NONE = "Not resolved"


class Status(str, Enum):
    RESOLVED = "Resolved"
    PARTIALLY_RESOLVED = "Partially Resolved"
    ESCALATED = "Escalated to Human"


class Category(str, Enum):
    ORDERS = "Orders & Payments"
    SHIPPING = "Shipping & Delivery"
    RETURNS = "Returns & Refunds"
    PRODUCT = "Product Information"
    ACCOUNT = "Account"
    GENERAL = "General"
    OTHER = "Other"


class Priority(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class AgentAnswer(BaseModel):
    """Structured output that Agents 1 and 2 must return (enforced by CrewAI)."""

    found: bool = Field(description="True only if the answer is fully supported by the sources")
    answer: str = Field(description="Customer-facing reply, or empty when found is false")
    sources: list[str] = Field(default_factory=list, description="Files or URLs used")
    needs_account_data: bool = Field(
        default=False,
        description=(
            "True if answering needs this customer's own records (a specific order, delivery, "
            "payment, refund or account) that only support staff can look up"
        ),
    )


SHEET_HEADERS = [
    "Ticket ID",
    "Timestamp",
    "Customer Query",
    "Category",
    "Priority",
    "Response",
    "Resolved By",
    "Status",
    "Sources",
]


def _new_ticket_id() -> str:
    return f"TKT-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


@dataclass
class Ticket:
    """One support interaction. Agent 3 fills category, priority and status."""

    query: str
    response: str
    resolved_by: ResolvedBy
    sources: list[str] = field(default_factory=list)
    needs_human: bool = False  # customer-specific data involved: staff must follow up
    ticket_id: str = field(default_factory=_new_ticket_id)
    timestamp: datetime = field(default_factory=datetime.now)
    category: Category = Category.OTHER
    priority: Priority = Priority.MEDIUM
    status: Status = Status.ESCALATED
    logged: bool = False
    log_message: str = ""

    def default_status(self) -> Status:
        """Rule-based status, used when Agent 3 is unavailable."""
        if self.needs_human or self.resolved_by is ResolvedBy.NONE:
            return Status.ESCALATED
        return Status.RESOLVED

    def to_row(self) -> list[str]:
        return [
            self.ticket_id,
            self.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            self.query,
            self.category.value,
            self.priority.value,
            self.response,
            self.resolved_by.value,
            self.status.value,
            ", ".join(self.sources),
        ]
