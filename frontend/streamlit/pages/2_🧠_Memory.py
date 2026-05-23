"""Memory inspector — list, search, and delete long-term semantic memories."""
from __future__ import annotations

import html
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

from frontend.streamlit.services import auth
from frontend.streamlit.services.api_client import ApiError
from frontend.streamlit.utils.components import empty_state, render_section_title
from frontend.streamlit.utils.styles import inject_theme


st.set_page_config(page_title="Memory — Maintainer's Copilot", page_icon="🧠", layout="wide")
inject_theme()
client = auth.require_auth()


with st.sidebar:
    if st.button("Sign out", use_container_width=True, type="secondary"):
        auth.logout()
        st.switch_page("app.py")


st.markdown(
    """
    <div style="display:flex; align-items:center; gap:12px; margin-bottom:8px;">
      <h1 style="margin:0; font-size:28px;">🧠 Memory</h1>
      <span style="color:var(--mc-text-muted); font-size:14px;">
        Long-term semantic memories — written explicitly via the <code>write_memory</code> tool.
      </span>
    </div>
    """,
    unsafe_allow_html=True,
)


# ── Search box ───────────────────────────────────────────────────────────────
search_col, k_col = st.columns([4, 1])
with search_col:
    query = st.text_input(
        "Search",
        placeholder="Search memories semantically…",
        label_visibility="collapsed",
        key="memory_query",
    )
with k_col:
    top_k = st.number_input(
        "top_k", min_value=1, max_value=20, value=5, label_visibility="collapsed"
    )


def _fmt_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso


def _render_memory_card(m: dict, score: float | None = None) -> None:
    content = m.get("content") or ""
    mem_type = m.get("memory_type", "semantic")
    created = _fmt_date(m.get("created_at"))
    mid = m.get("id", "")

    score_html = ""
    if score is not None:
        pct = max(0.0, min(1.0, float(score))) * 100
        score_html = (
            f'<span style="font-family:\'JetBrains Mono\', monospace; font-size:11px; '
            f'color:var(--mc-green); margin-left:8px;">{pct:.1f}% match</span>'
        )

    st.markdown(
        f"""
        <div class="mc-chunk" style="margin-bottom:12px;">
          <div class="mc-chunk-head">
            <div>
              <span class="mc-label mc-label-{mem_type}">{html.escape(mem_type)}</span>
              <span style="color:var(--mc-text-muted); font-size:12px; margin-left:8px;
                           font-family:'JetBrains Mono', monospace;">{html.escape(created)}</span>
              {score_html}
            </div>
            <span style="color:var(--mc-text-muted); font-size:10px; font-family:'JetBrains Mono', monospace;">
              {html.escape(mid[:8])}
            </span>
          </div>
          <div style="font-size:14px; line-height:1.6; color:var(--mc-text); margin-top:6px;">
            {html.escape(content)}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_actions = st.columns([10, 1])
    with col_actions[1]:
        if st.button("🗑️", key=f"del_{mid}", help="Delete this memory"):
            try:
                client.delete_memory(mid)
                st.toast("Memory deleted.")
                st.rerun()
            except ApiError as exc:
                st.error(f"Delete failed: {exc.message}")


# ── Results ──────────────────────────────────────────────────────────────────
if query.strip():
    render_section_title(f"Search results for: \"{query}\"", icon="🔎")
    try:
        results = client.search_memories(query.strip(), top_k=int(top_k))
        if not results:
            empty_state("No matching memories found.", icon="🤷")
        else:
            for r in results:
                _render_memory_card(r, score=r.get("score"))
    except ApiError as exc:
        st.error(f"Search failed: {exc.message}")
else:
    render_section_title("All memories", icon="📚")
    try:
        memories = client.list_memories()
        if not memories:
            empty_state(
                "No memories yet. The chatbot writes here only when you ask it to remember something explicitly.",
                icon="💭",
            )
        else:
            st.markdown(
                f'<div style="color:var(--mc-text-muted); font-size:13px; margin-bottom:12px;">'
                f"{len(memories)} memory{'ies' if len(memories) != 1 else ''} stored."
                f'</div>',
                unsafe_allow_html=True,
            )
            for m in memories:
                _render_memory_card(m)
    except ApiError as exc:
        st.error(f"Could not load memories: {exc.message}")
