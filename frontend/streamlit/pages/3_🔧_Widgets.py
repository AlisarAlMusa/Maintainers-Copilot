"""Widget configuration — admin-only widget CRUD + embed snippet generator."""
from __future__ import annotations

import html
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

from frontend.streamlit.services import auth
from frontend.streamlit.services.api_client import ApiError
from frontend.streamlit.utils.components import empty_state, render_section_title
from frontend.streamlit.utils.styles import inject_theme


st.set_page_config(page_title="Widgets — Maintainer's Copilot", page_icon="🔧", layout="wide")
inject_theme()
client = auth.require_auth()

with st.sidebar:
    if st.button("Sign out", use_container_width=True, type="secondary"):
        auth.logout()
        st.switch_page("app.py")


if not auth.is_admin():
    st.error("Admin access required. Ask an admin to grant you the `admin` role.")
    st.stop()


# ── Header ───────────────────────────────────────────────────────────────────
st.markdown(
    """
    <div style="display:flex; align-items:center; gap:12px; margin-bottom:8px;">
      <h1 style="margin:0; font-size:28px;">🔧 Widgets</h1>
      <span style="color:var(--mc-text-muted); font-size:14px;">
        Configure embeddable chat widgets — origin allowlist, theme, enabled tools.
      </span>
    </div>
    """,
    unsafe_allow_html=True,
)


WIDGET_HOST = os.environ.get("WIDGET_PUBLIC_HOST", "http://localhost:8080")
API_PUBLIC = os.environ.get("API_PUBLIC_HOST", "http://localhost:8000")


# ── Create widget form ───────────────────────────────────────────────────────
with st.expander("➕ Create new widget", expanded=False):
    with st.form("create_widget", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            name = st.text_input("Name", placeholder="Acme Docs Helper")
            greeting = st.text_input(
                "Greeting",
                placeholder="Hi! Ask me about Acme.",
            )
            theme = st.color_picker("Theme color", value="#2F81F7")
        with c2:
            position = st.selectbox(
                "Position", ["bottom-right", "bottom-left", "top-right", "top-left"]
            )
            origins_raw = st.text_area(
                "Allowed origins (one per line, empty = open in dev)",
                placeholder="https://acme.com\nhttps://docs.acme.com",
                height=100,
            )
            enabled_tools = st.multiselect(
                "Enabled tools",
                ["classify_issue", "extract_entities", "summarize_issue", "rag_search"],
                default=["classify_issue", "extract_entities", "rag_search"],
            )

        if st.form_submit_button("Create widget", use_container_width=True):
            if not name.strip():
                st.error("Name is required.")
            else:
                origins = [o.strip() for o in (origins_raw or "").splitlines() if o.strip()]
                try:
                    widget = client.create_widget({
                        "name": name.strip(),
                        "greeting": greeting.strip() or None,
                        "theme_color": theme,
                        "position": position,
                        "allowed_origins": origins,
                        "enabled_tools": enabled_tools,
                    })
                    st.success(f"Widget created: {widget['public_widget_id']}")
                    st.rerun()
                except ApiError as exc:
                    st.error(f"Create failed: {exc.message}")


# ── List widgets ─────────────────────────────────────────────────────────────
render_section_title("Configured widgets", icon="📦")

try:
    widgets = client.list_widgets()
except ApiError as exc:
    st.error(f"Could not load widgets: {exc.message}")
    widgets = []


if not widgets:
    empty_state("No widgets configured yet. Create one above to get started.", icon="🪄")

for w in widgets:
    wid = w["id"]
    public_id = w["public_widget_id"]
    is_active = w["is_active"]

    status_color = "var(--mc-green)" if is_active else "var(--mc-text-muted)"
    status_label = "ACTIVE" if is_active else "DISABLED"

    st.markdown(
        f"""
        <div class="mc-chunk" style="margin-bottom:12px; padding:16px 18px;">
          <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
            <div>
              <div style="font-weight:600; font-size:16px;">{html.escape(w['name'])}</div>
              <div style="font-family:'JetBrains Mono', monospace; font-size:11px;
                          color:var(--mc-text-muted);">{html.escape(public_id)}</div>
            </div>
            <div>
              <span style="padding:3px 10px; border-radius:999px; font-size:10px;
                           font-weight:600; letter-spacing:0.05em;
                           background:{status_color}20; color:{status_color};">{status_label}</span>
              <span style="display:inline-block; width:14px; height:14px; border-radius:50%;
                           background:{html.escape(w['theme_color'])}; margin-left:8px;
                           vertical-align:middle;"></span>
            </div>
          </div>
          <div style="font-size:12px; color:var(--mc-text-muted); margin-bottom:4px;">
            Origins: <span style="font-family:'JetBrains Mono', monospace; color:var(--mc-text);">
              {html.escape(", ".join(w['allowed_origins']) or '(open — dev only)')}
            </span>
          </div>
          <div style="font-size:12px; color:var(--mc-text-muted);">
            Tools: <span style="font-family:'JetBrains Mono', monospace; color:var(--mc-text);">
              {html.escape(", ".join(w['enabled_tools']))}
            </span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Embed snippet
    snippet = (
        f'<script src="{WIDGET_HOST}/widget-loader.js"\n'
        f'  data-widget-id="{public_id}"\n'
        f'  data-api-base="{API_PUBLIC}"\n'
        f'  defer></script>'
    )
    with st.expander("📋 Embed snippet"):
        st.code(snippet, language="html")
        st.caption(
            "Paste this script tag anywhere in the host page's `<body>`. "
            "The loader injects an iframe and handles resize via postMessage."
        )

    col_t, col_d = st.columns([3, 1])
    with col_t:
        new_active = st.toggle(
            "Active",
            value=is_active,
            key=f"toggle_{wid}",
            label_visibility="collapsed",
        )
        if new_active != is_active:
            try:
                client.update_widget(wid, {"is_active": new_active})
                st.rerun()
            except ApiError as exc:
                st.error(f"Update failed: {exc.message}")
    with col_d:
        if st.button("Delete", key=f"del_{wid}", type="secondary", use_container_width=True):
            try:
                client.delete_widget(wid)
                st.toast("Widget deleted.")
                st.rerun()
            except ApiError as exc:
                st.error(f"Delete failed: {exc.message}")
    st.divider()
