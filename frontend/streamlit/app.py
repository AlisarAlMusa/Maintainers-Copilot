"""Streamlit app entry point — login gate + landing page."""
from __future__ import annotations

import sys
from pathlib import Path

# Make `frontend.streamlit.*` imports work when Streamlit launches this file directly.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

from frontend.streamlit.services import auth
from frontend.streamlit.utils.styles import inject_theme


st.set_page_config(
    page_title="Maintainer's Copilot",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()


def _render_login() -> None:
    # Center the form using 3 columns; everything lives inside the middle one.
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.markdown(
            """
            <div style="text-align:center; padding:48px 0 24px 0;">
              <div class="mc-login-title">Maintainer's Copilot</div>
              <div class="mc-login-subtitle">Sign in to triage issues faster with grounded AI.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_register = st.tabs(["Sign in", "Create account"])

        with tab_login:
            with st.form("login_form", clear_on_submit=False):
                email = st.text_input("Email", placeholder="you@example.com")
                password = st.text_input("Password", type="password", placeholder="••••••••")
                submitted = st.form_submit_button("Sign in", use_container_width=True)
                if submitted:
                    if not email or not password:
                        st.error("Email and password are required.")
                    else:
                        ok, err = auth.login(email, password)
                        if ok:
                            st.success("Signed in.")
                            st.rerun()
                        else:
                            st.error(err or "Login failed.")

        with tab_register:
            with st.form("register_form", clear_on_submit=False):
                email_r = st.text_input("Email ", placeholder="you@example.com", key="r_email")
                password_r = st.text_input(
                    "Password ", type="password", placeholder="at least 8 characters", key="r_pwd"
                )
                submitted_r = st.form_submit_button("Create account", use_container_width=True)
                if submitted_r:
                    if not email_r or not password_r:
                        st.error("Email and password are required.")
                    elif len(password_r) < 8:
                        st.error("Password must be at least 8 characters.")
                    else:
                        ok, err = auth.register(email_r, password_r)
                        if ok:
                            st.success("Account created.")
                            st.rerun()
                        else:
                            st.error(err or "Registration failed.")


def _render_landing() -> None:
    user = auth.current_user() or {}
    with st.sidebar:
        st.markdown(
            f"""
            <div style="padding: 8px 4px 16px 4px;">
              <div style="font-size:13px; color:var(--mc-text-muted);">Signed in as</div>
              <div style="font-weight:600; font-size:14px; word-break:break-all;">{user.get('email','user')}</div>
              <div style="font-size:11px; color:var(--mc-text-muted); margin-top:4px;
                          font-family:'JetBrains Mono', monospace;">
                {'admin' if auth.is_admin() else 'maintainer'}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.divider()
        if st.button("Sign out", use_container_width=True, type="secondary"):
            auth.logout()
            st.rerun()

    st.markdown(
        """
        <div style="max-width: 760px; margin: 32px auto;">
          <h1 style="font-size:36px; background:linear-gradient(135deg, #58A6FF 0%, #BC8CFF 100%);
                     -webkit-background-clip:text; -webkit-text-fill-color:transparent;">
            Welcome to your Copilot
          </h1>
          <p style="font-size:16px; color:var(--mc-text-muted); line-height:1.6;">
            Use the sidebar to triage issues, inspect memory, configure embeddable widgets,
            or review evaluation reports. Every action is traced and audited.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3)
    cards = [
        ("💬", "Chat", "Triage issues with full tool support — classify, NER, RAG."),
        ("🧠", "Memory", "Inspect and manage long-term semantic memory."),
        ("🔧", "Widgets", "Configure embeddable chat widgets for host apps."),
    ]
    for col, (icon, title, desc) in zip([col1, col2, col3], cards):
        with col:
            st.markdown(
                f"""
                <div class="mc-chunk" style="text-align:center; padding:24px 16px;">
                  <div style="font-size:32px; margin-bottom:8px;">{icon}</div>
                  <div style="font-weight:600; font-size:16px; margin-bottom:6px;">{title}</div>
                  <div style="font-size:13px; color:var(--mc-text-muted); line-height:1.5;">{desc}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def main() -> None:
    if not auth.is_authenticated():
        _render_login()
    else:
        _render_landing()


if __name__ == "__main__":
    main()
