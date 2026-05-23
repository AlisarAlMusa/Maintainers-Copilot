"""Reusable Streamlit UI components: chat bubbles, tool badges, evidence cards."""
from __future__ import annotations

import html
import re
from typing import Any

import streamlit as st


# Map NER entity labels (from model server) to CSS classes
_ENTITY_CSS = {
    "VERSION": "mc-entity mc-entity-version",
    "DOTTED_API": "mc-entity mc-entity-api",
    "ERROR": "mc-entity mc-entity-error",
    "EXCEPTION": "mc-entity mc-entity-error",
    "BACKTICK_SYMBOL": "mc-entity mc-entity-api",
    "PYTHON_CALL": "mc-entity mc-entity-api",
}


def _entity_class(label: str) -> str:
    return _ENTITY_CSS.get(label, "mc-entity mc-entity-default")


def _label_class(label: str | None) -> str:
    if not label:
        return ""
    norm = label.lower().strip()
    return f"mc-label mc-label-{norm}" if norm in {"bug", "feature", "docs", "question"} else "mc-label"


def render_message(role: str, content: str, meta: str | None = None) -> None:
    """Render one chat bubble (user or assistant)."""
    safe = html.escape(content).replace("\n", "<br>")
    cls = "mc-msg mc-msg-user" if role == "user" else "mc-msg mc-msg-assistant"
    meta_html = f'<div class="mc-msg-meta">{html.escape(meta)}</div>' if meta else ""
    st.markdown(f'<div class="{cls}">{safe}{meta_html}</div>', unsafe_allow_html=True)


def render_tool_badges(tools: list[str]) -> None:
    if not tools:
        return
    pretty = {
        "classify_issue": "🏷️ classify",
        "extract_entities": "🔍 entities",
        "summarize_issue": "📝 summarize",
        "rag_search": "📚 rag search",
        "write_memory": "💾 memory",
    }
    badges = "".join(
        f'<span class="mc-tool-badge">{pretty.get(t, t)}</span>' for t in tools
    )
    st.markdown(badges, unsafe_allow_html=True)


def render_label_badge(label: str | None) -> str:
    if not label:
        return ""
    cls = _label_class(label)
    return f'<span class="{cls}">{html.escape(label)}</span>'


def render_confidence(score: float | None) -> None:
    if score is None:
        return
    pct = max(0.0, min(1.0, score)) * 100
    if score >= 0.75:
        klass = "mc-conf-high"
    elif score >= 0.5:
        klass = "mc-conf-mid"
    else:
        klass = "mc-conf-low"
    st.markdown(
        f"""
        <div style="margin-top:6px;">
          <div style="display:flex; justify-content:space-between; font-size:12px; color:var(--mc-text-muted); margin-bottom:4px;">
            <span>Confidence</span>
            <span style="font-family:'JetBrains Mono', monospace;">{pct:.1f}%</span>
          </div>
          <div class="mc-conf-track"><div class="mc-conf-fill {klass}" style="width:{pct}%;"></div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_entities(entities: list[str | dict]) -> None:
    """Render NER entities as pills.

    Accepts either:
      - list[str] like ["pandas 2.1.0", "df.fillna"]
      - list[dict] like [{"text": "...", "label": "VERSION"}]
    """
    if not entities:
        return
    pills: list[str] = []
    for e in entities:
        if isinstance(e, dict):
            text = str(e.get("text", ""))
            cls = _entity_class(str(e.get("label", "")))
        else:
            text = str(e)
            cls = "mc-entity mc-entity-default"
        if text:
            pills.append(f'<span class="{cls}">{html.escape(text)}</span>')
    if pills:
        st.markdown(" ".join(pills), unsafe_allow_html=True)


def _strip_html(text: str) -> str:
    """Remove HTML tags and unescape HTML entities to get plain text."""
    text = re.sub(r'<[^>]+>', '', text)
    return html.unescape(text).strip()


def render_chunk_card(chunk: dict[str, Any]) -> None:
    """Render one retrieved-chunk card."""
    url = chunk.get("url") or chunk.get("source_url") or ""
    label = chunk.get("label") or chunk.get("canonical_label")
    score = chunk.get("rerank_score")
    preview = _strip_html((chunk.get("preview") or "").strip())
    rank = chunk.get("rank")

    score_html = ""
    if score is not None:
        score_pct = max(0.0, min(1.0, float(score))) * 100
        score_html = (
            f'<span style="font-family:\'JetBrains Mono\', monospace; font-size:11px; '
            f'color:var(--mc-green); margin-left:8px;">{score_pct:.1f}%</span>'
        )

    label_html = render_label_badge(label)
    rank_html = (
        f'<span style="color:var(--mc-text-muted); font-size:11px; font-family:monospace;">#{rank}</span>'
        if rank else ""
    )

    st.markdown(
        f"""
        <div class="mc-chunk">
          <div class="mc-chunk-head">
            <div>
              {rank_html} <a class="mc-chunk-link" href="{html.escape(url)}" target="_blank">{html.escape(url.split('/')[-1] or url)}</a>
              {label_html}
            </div>
            {score_html}
          </div>
          <div class="mc-chunk-preview">{html.escape(preview)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_title(title: str, icon: str = "") -> None:
    st.markdown(
        f"""
        <div style="margin: 16px 0 8px 0; font-size: 13px; font-weight: 600;
                    color: var(--mc-text-muted); text-transform: uppercase;
                    letter-spacing: 0.05em;">
          {icon} {html.escape(title)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def empty_state(message: str, icon: str = "💭") -> None:
    st.markdown(
        f"""
        <div style="text-align:center; padding:48px 20px; color:var(--mc-text-muted);">
          <div style="font-size:36px; margin-bottom:12px;">{icon}</div>
          <div style="font-size:14px;">{html.escape(message)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
