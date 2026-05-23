"""Session state helpers for Streamlit auth flow."""
from __future__ import annotations

import streamlit as st

from frontend.streamlit.services.api_client import ApiClient, ApiError


def get_client() -> ApiClient:
    """Return a request-scoped ApiClient with the current JWT bound."""
    token = st.session_state.get("token")
    return ApiClient(token=token)


def is_authenticated() -> bool:
    return bool(st.session_state.get("token"))


def current_user() -> dict | None:
    return st.session_state.get("user")


def is_admin() -> bool:
    user = current_user() or {}
    return bool(user.get("is_superuser") or user.get("role") == "admin")


def login(email: str, password: str) -> tuple[bool, str | None]:
    client = ApiClient()
    try:
        token = client.login(email, password)
    except ApiError as exc:
        return False, exc.message
    st.session_state["token"] = token
    # fetch profile
    client.set_token(token)
    try:
        user = client.me()
        st.session_state["user"] = user
    except ApiError:
        st.session_state["user"] = {"email": email}
    return True, None


def register(email: str, password: str) -> tuple[bool, str | None]:
    client = ApiClient()
    try:
        client.register(email, password)
    except ApiError as exc:
        return False, exc.message
    return login(email, password)


def logout() -> None:
    for key in ("token", "user", "active_conversation_id", "messages", "last_response"):
        st.session_state.pop(key, None)


def require_auth() -> ApiClient:
    """Page-level guard: redirect to login if not authenticated."""
    if not is_authenticated():
        st.warning("Please log in to access this page.")
        st.page_link("app.py", label="Go to login", icon=":material/login:")
        st.stop()
    return get_client()
