"""Chat page — main conversation surface with evidence panel."""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import os
from datetime import datetime

import streamlit as st

from frontend.streamlit.services import auth
from frontend.streamlit.services.api_client import ApiError
from frontend.streamlit.utils.components import (
    empty_state,
    render_chunk_card,
    render_confidence,
    render_entities,
    render_label_badge,
    render_message,
    render_section_title,
    render_tool_badges,
)
from frontend.streamlit.utils.styles import inject_theme


st.set_page_config(page_title="Chat — Maintainer's Copilot", page_icon="💬", layout="wide")
inject_theme()
client = auth.require_auth()


# ── Sidebar: conversation switcher ──────────────────────────────────────────
def _load_conversations() -> list[dict]:
    try:
        return client.list_conversations()
    except ApiError as exc:
        st.sidebar.error(f"Could not load conversations: {exc.message}")
        return []


with st.sidebar:
    st.markdown(
        '<div style="font-weight:600; font-size:14px; margin-bottom:8px;">Conversations</div>',
        unsafe_allow_html=True,
    )

    if st.button("➕ New conversation", use_container_width=True):
        try:
            conv = client.create_conversation()
            st.session_state["active_conversation_id"] = conv["id"]
            st.session_state["messages"] = []
            st.session_state.pop("last_response", None)
            st.rerun()
        except ApiError as exc:
            st.error(f"Failed: {exc.message}")

    convs = _load_conversations()
    active_id = st.session_state.get("active_conversation_id")
    for c in convs:
        label = c.get("title") or f"#{c['id'][:8]}"
        is_active = c["id"] == active_id
        prefix = "▶ " if is_active else "   "
        if st.button(
            f"{prefix}{label}",
            key=f"conv_{c['id']}",
            use_container_width=True,
            type="primary" if is_active else "secondary",
        ):
            st.session_state["active_conversation_id"] = c["id"]
            # Load messages for this conversation
            try:
                msgs = client.get_messages(c["id"])
                st.session_state["messages"] = [
                    {"role": m["role"], "content": m["content"], "created_at": m.get("created_at")}
                    for m in msgs
                ]
                st.session_state.pop("last_response", None)
            except ApiError as exc:
                st.error(f"Failed to load: {exc.message}")
            st.rerun()

    st.divider()
    if st.button("Sign out", use_container_width=True, type="secondary"):
        auth.logout()
        st.switch_page("app.py")


# ── Main content ─────────────────────────────────────────────────────────────
st.markdown(
    """
    <div style="display:flex; align-items:center; gap:12px; margin-bottom:8px;">
      <h1 style="margin:0; font-size:28px;">💬 Chat</h1>
      <span style="color:var(--mc-text-muted); font-size:14px;">
        Triage issues with classify · NER · RAG · memory
      </span>
    </div>
    """,
    unsafe_allow_html=True,
)

col_chat, col_evidence = st.columns([1.6, 1.0], gap="medium")

# ── Chat column ──────────────────────────────────────────────────────────────
with col_chat:
    msgs = st.session_state.get("messages", [])

    # Scrollable message area
    chat_container = st.container(height=520, border=True)
    with chat_container:
        if not msgs:
            empty_state(
                "Start a conversation. Paste an issue, ask a question, or describe what you're triaging.",
                icon="✨",
            )
        for m in msgs:
            ts = m.get("created_at", "")
            meta = ""
            if ts:
                try:
                    meta = datetime.fromisoformat(ts.replace("Z", "+00:00")).strftime("%H:%M")
                except Exception:
                    meta = ""
            render_message(m["role"], m["content"], meta=meta)

    # Input
    with st.form("chat_form", clear_on_submit=True):
        user_msg = st.text_area(
            "Message",
            placeholder="Ask anything, or paste an issue title + body...",
            label_visibility="collapsed",
            height=80,
        )
        col_send, col_issue = st.columns([1, 4])
        with col_send:
            sent = st.form_submit_button("Send  ↵", use_container_width=True)
        with col_issue:
            issue_text = st.text_input(
                "Optional issue text",
                placeholder="(optional) raw GitHub issue body to attach",
                label_visibility="collapsed",
            )

        if sent and user_msg.strip():
            conv_id = st.session_state.get("active_conversation_id")
            with st.spinner("Triaging..."):
                try:
                    resp = client.send_message(
                        message=user_msg.strip(),
                        conversation_id=conv_id,
                        issue_text=issue_text.strip() or None,
                    )
                    st.session_state["active_conversation_id"] = resp["conversation_id"]
                    st.session_state["last_response"] = resp
                    new_msgs = list(msgs)
                    new_msgs.append(
                        {"role": "user", "content": user_msg.strip(), "created_at": ""}
                    )
                    new_msgs.append(
                        {"role": "assistant", "content": resp["answer"], "created_at": ""}
                    )
                    st.session_state["messages"] = new_msgs
                    st.rerun()
                except ApiError as exc:
                    st.error(f"Error: {exc.message} ({exc.code})")

# ── Evidence panel ───────────────────────────────────────────────────────────
with col_evidence:
    last = st.session_state.get("last_response")

    st.markdown(
        '<div style="font-weight:600; font-size:16px; margin-bottom:8px;">🔬 Evidence</div>',
        unsafe_allow_html=True,
    )

    if not last:
        empty_state(
            "Send a message to see retrieved sources, tools used, and a link to the full trace.",
            icon="📊",
        )
    else:
        # Tools used
        render_section_title("Tools fired", icon="⚙️")
        render_tool_badges(last.get("tools_used", []))

        # Classification result
        classification = last.get("classification")
        if classification:
            render_section_title("Classification", icon="🏷️")
            label_html = render_label_badge(classification.get("label"))
            model_name = classification.get("model_name", "")
            st.markdown(
                f"""
                <div style="display:flex; align-items:center; gap:10px;">
                  {label_html}
                  <span style="font-size:11px; color:var(--mc-text-muted); font-family:'JetBrains Mono', monospace;">
                    {model_name}
                  </span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            render_confidence(classification.get("confidence"))

        # Entities
        entities = last.get("entities")
        if entities:
            render_section_title("Entities", icon="🔍")
            render_entities(entities)

        # Trace link
        trace_id = last.get("trace_id")
        if trace_id:
            jaeger_port = os.environ.get("JAEGER_PORT", "16686")
            trace_url = f"http://localhost:{jaeger_port}/trace/{trace_id}"
            st.markdown(
                f"""
                <div style="margin-top:12px;">
                  <a href="{trace_url}" target="_blank"
                     style="display:inline-flex; align-items:center; gap:6px; padding:6px 12px;
                            background:var(--mc-surface); border:1px solid var(--mc-border);
                            border-radius:8px; color:var(--mc-blue-hi); text-decoration:none;
                            font-size:12px; font-family:'JetBrains Mono', monospace;">
                    🔗 trace · {trace_id[:12]}...
                  </a>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Retrieved chunks — try parsing them from the assistant's answer.
        # The backend exposes them via the rag.retrieved_chunks log; we synthesize them here
        # from the tool result preview embedded in the answer (URLs visible).
        render_section_title("Conversation", icon="🆔")
        st.markdown(
            f"""
            <div style="font-family:'JetBrains Mono', monospace; font-size:11px;
                        color:var(--mc-text-muted); word-break:break-all;">
              {last.get('conversation_id','')}
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Show chunks if the backend response included them.
        chunks = last.get("retrieved_chunks") or []
        if chunks:
            render_section_title(f"Retrieved sources ({len(chunks)})", icon="📚")
            for c in chunks[:5]:
                render_chunk_card(c)
        else:
            # Best-effort: extract URLs from the assistant answer so users see citations
            import re

            urls = re.findall(r"https?://github\.com/[^\s)\]]+", last.get("answer", ""))
            if urls:
                render_section_title("Cited issues", icon="🔗")
                seen: set[str] = set()
                for u in urls:
                    u_clean = u.rstrip(".,);")
                    if u_clean in seen:
                        continue
                    seen.add(u_clean)
                    render_chunk_card({"url": u_clean, "preview": ""})
