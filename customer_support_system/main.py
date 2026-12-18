"""Command-line interface.

    python main.py                          # interactive chat
    python main.py "What is your return policy?"   # answer one question and exit
"""

from __future__ import annotations

import logging
import sys

from models import Ticket
from pipeline import build_pipeline


def print_ticket(ticket: Ticket) -> None:
    print("\n" + "=" * 70)
    print(f"Ticket     : {ticket.ticket_id}")
    print(f"Answered by: {ticket.resolved_by.value}")
    print(f"Status     : {ticket.status.value}  |  Category: {ticket.category.value}"
          f"  |  Priority: {ticket.priority.value}")
    if ticket.sources:
        print(f"Sources    : {', '.join(ticket.sources)}")
    print(f"Sheet      : {ticket.log_message}")
    print("-" * 70)
    print(ticket.response)
    print("=" * 70 + "\n")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # CrewAI / HTTP libraries are chatty at INFO level.
    for noisy in ("httpx", "openai", "LiteLLM", "faiss"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    try:
        pipeline = build_pipeline()
    except RuntimeError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    if len(sys.argv) > 1:
        print_ticket(pipeline.handle(" ".join(sys.argv[1:])))
        return 0

    print("Customer Support System - type your question, or 'exit' to quit.")
    while True:
        try:
            query = input("\nCustomer: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if query.lower() in {"exit", "quit", "q"}:
            break
        if not query:
            continue
        try:
            print_ticket(pipeline.handle(query))
        except ValueError as exc:
            print(f"Invalid query: {exc}")
    print("Goodbye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
