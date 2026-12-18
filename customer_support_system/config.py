"""Central configuration, read once from environment variables / a .env file.

Every tunable value lives here so the rest of the code never calls os.getenv directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")  # project-local .env first
load_dotenv()  # then any .env in the current working directory


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value else default


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value else default


def _env_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    if not value:
        return default
    path = Path(value)
    return path if path.is_absolute() else BASE_DIR / path


@dataclass(frozen=True)
class Settings:
    # Business / LLM
    company_name: str
    llm_model: str
    llm_temperature: float
    embedding_model: str

    # RAG (Agent 1)
    knowledge_base_dir: Path
    vector_store_dir: Path
    chunk_size: int
    chunk_overlap: int
    rag_top_k: int
    rag_min_relevance: float

    # Web research (Agent 2)
    serper_api_key: str | None
    web_max_results: int
    web_max_chars_per_page: int
    web_timeout_seconds: int

    # Sheet logging (Agent 3)
    sheet_backend: str  # "excel" or "google"
    excel_path: Path
    google_sheet_id: str | None
    google_worksheet: str
    google_credentials_file: Path

    verbose: bool

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            company_name=os.getenv("COMPANY_NAME", "StepStyle"),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            llm_temperature=_env_float("LLM_TEMPERATURE", 0.2),
            embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
            knowledge_base_dir=_env_path("KNOWLEDGE_BASE_DIR", BASE_DIR / "knowledge_base"),
            vector_store_dir=_env_path("VECTOR_STORE_DIR", BASE_DIR / "vector_store"),
            chunk_size=_env_int("CHUNK_SIZE", 800),
            chunk_overlap=_env_int("CHUNK_OVERLAP", 150),
            rag_top_k=_env_int("RAG_TOP_K", 4),
            rag_min_relevance=_env_float("RAG_MIN_RELEVANCE", 0.25),
            serper_api_key=os.getenv("SERPER_API_KEY") or None,
            web_max_results=_env_int("WEB_MAX_RESULTS", 5),
            web_max_chars_per_page=_env_int("WEB_MAX_CHARS_PER_PAGE", 4000),
            web_timeout_seconds=_env_int("WEB_TIMEOUT_SECONDS", 15),
            sheet_backend=os.getenv("SHEET_BACKEND", "excel").strip().lower(),
            excel_path=_env_path("EXCEL_PATH", BASE_DIR / "support_log.xlsx"),
            google_sheet_id=os.getenv("GOOGLE_SHEET_ID") or None,
            google_worksheet=os.getenv("GOOGLE_WORKSHEET", "Support Log"),
            google_credentials_file=_env_path(
                "GOOGLE_CREDENTIALS_FILE", BASE_DIR / "service_account.json"
            ),
            verbose=os.getenv("CREW_VERBOSE", "false").strip().lower() in {"1", "true", "yes"},
        )

    def validate(self) -> None:
        """Fail fast with a readable message instead of a deep stack trace later."""
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY is not set. Add it to your .env file.")
        if self.sheet_backend not in {"excel", "google"}:
            raise RuntimeError("SHEET_BACKEND must be 'excel' or 'google'.")
        if self.sheet_backend == "google":
            if not self.google_sheet_id:
                raise RuntimeError("SHEET_BACKEND=google requires GOOGLE_SHEET_ID.")
            if not self.google_credentials_file.exists():
                raise RuntimeError(
                    f"Google credentials file not found: {self.google_credentials_file}"
                )
        if not self.knowledge_base_dir.is_dir():
            raise RuntimeError(f"Knowledge base folder not found: {self.knowledge_base_dir}")
