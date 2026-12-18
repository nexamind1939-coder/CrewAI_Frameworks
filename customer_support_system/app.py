"""Streamlit web UI.   Run:  streamlit run app.py"""

from __future__ import annotations

import logging

import streamlit as st

from config import Settings
from pipeline import build_pipeline

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

settings = Settings.from_env()
st.set_page_config(page_title=f"{settings.company_name} Support", page_icon="💬")


@st.cache_resource(show_spinner="Loading knowledge base...")
def get_pipeline():
    return build_pipeline(settings)


st.title(f"💬 {settings.company_name} Customer Support")
st.caption(
    "Agent 1 searches the knowledge base (RAG) → Agent 2 researches the web if needed → "
    "Agent 3 logs every ticket to the support sheet."
)

try:
    pipeline = get_pipeline()
except RuntimeError as exc:
    st.error(f"Configuration error: {exc}")
    st.stop()

if "history" not in st.session_state:
    st.session_state.history = []

for role, content in st.session_state.history:
    with st.chat_message(role):
        st.markdown(content)

if query := st.chat_input("Ask a question about orders, shipping, returns..."):
    st.session_state.history.append(("user", query))
    with st.chat_message("user"):
        st.markdown(query)

    with st.chat_message("assistant"):
        with st.spinner("Agents are working on your question..."):
            try:
                ticket = pipeline.handle(query)
            except ValueError as exc:
                st.warning(str(exc))
                st.stop()
        st.markdown(ticket.response)
        meta = (
            f"**{ticket.ticket_id}** · {ticket.resolved_by.value} · Status: {ticket.status.value}"
            f" · {ticket.category.value} · Priority: {ticket.priority.value}"
        )
        if ticket.sources:
            meta += "  \nSources: " + ", ".join(ticket.sources)
        meta += f"  \n_{ticket.log_message}_"
        st.caption(meta)
    st.session_state.history.append(("assistant", ticket.response))

with st.sidebar:
    st.subheader("Support log")
    st.write(f"Backend: **{settings.sheet_backend}**")
    st.write(pipeline.sheet.location)
    if settings.sheet_backend == "excel" and settings.excel_path.exists():
        st.download_button(
            "Download Excel log",
            settings.excel_path.read_bytes(),
            file_name=settings.excel_path.name,
        )
