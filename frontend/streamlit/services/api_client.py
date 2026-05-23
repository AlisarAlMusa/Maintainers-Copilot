"""Sync HTTP client wrapping the FastAPI backend for Streamlit pages."""
from __future__ import annotations

import os
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ApiClient:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self.base_url = (base_url or os.environ.get("API_BASE_URL", "http://api:8000")).rstrip("/")
        self._token = token
        self._client = httpx.Client(timeout=60.0, follow_redirects=True)

    def set_token(self, token: str | None) -> None:
        self._token = token

    # ── helpers ────────────────────────────────────────────────────────────
    def _headers(self, extra: dict | None = None) -> dict:
        headers: dict = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if extra:
            headers.update(extra)
        return headers

    def _raise(self, resp: httpx.Response) -> None:
        if resp.is_success:
            return
        try:
            body = resp.json()
        except Exception:
            raise ApiError(resp.status_code, "UNKNOWN", resp.text or "Request failed")
        err = body.get("error") or body
        code = err.get("code", str(resp.status_code))
        msg = err.get("message") or body.get("detail") or "Request failed"
        raise ApiError(resp.status_code, code, str(msg))

    # ── auth ──────────────────────────────────────────────────────────────
    def login(self, email: str, password: str) -> str:
        resp = self._client.post(
            f"{self.base_url}/v1/auth/jwt/login",
            data={"username": email, "password": password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self._raise(resp)
        return resp.json()["access_token"]

    def register(self, email: str, password: str) -> dict:
        resp = self._client.post(
            f"{self.base_url}/v1/auth/register",
            json={"email": email, "password": password},
        )
        self._raise(resp)
        return resp.json()

    def me(self) -> dict:
        resp = self._client.get(f"{self.base_url}/v1/auth/users/me", headers=self._headers())
        self._raise(resp)
        return resp.json()

    # ── chat ──────────────────────────────────────────────────────────────
    def list_conversations(self) -> list[dict]:
        resp = self._client.get(f"{self.base_url}/v1/chat/conversations", headers=self._headers())
        self._raise(resp)
        return resp.json()

    def create_conversation(self) -> dict:
        resp = self._client.post(f"{self.base_url}/v1/chat/conversations", headers=self._headers())
        self._raise(resp)
        return resp.json()

    def get_messages(self, conversation_id: str) -> list[dict]:
        resp = self._client.get(
            f"{self.base_url}/v1/chat/conversations/{conversation_id}",
            headers=self._headers(),
        )
        self._raise(resp)
        return resp.json()

    def send_message(
        self,
        message: str,
        conversation_id: str | None = None,
        issue_text: str | None = None,
    ) -> dict:
        payload: dict[str, Any] = {"message": message}
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if issue_text:
            payload["issue_text"] = issue_text
        resp = self._client.post(
            f"{self.base_url}/v1/chat/messages",
            json=payload,
            headers=self._headers({"Content-Type": "application/json"}),
        )
        self._raise(resp)
        return resp.json()

    def delete_conversation(self, conversation_id: str) -> None:
        resp = self._client.delete(
            f"{self.base_url}/v1/chat/conversations/{conversation_id}",
            headers=self._headers(),
        )
        self._raise(resp)

    # ── memory ────────────────────────────────────────────────────────────
    def list_memories(self) -> list[dict]:
        resp = self._client.get(f"{self.base_url}/v1/memory", headers=self._headers())
        self._raise(resp)
        return resp.json()

    def search_memories(self, query: str, top_k: int = 5) -> list[dict]:
        resp = self._client.post(
            f"{self.base_url}/v1/memory/search",
            json={"query": query, "top_k": top_k},
            headers=self._headers({"Content-Type": "application/json"}),
        )
        self._raise(resp)
        return resp.json()

    def delete_memory(self, memory_id: str) -> None:
        resp = self._client.delete(
            f"{self.base_url}/v1/memory/{memory_id}", headers=self._headers()
        )
        self._raise(resp)

    # ── widgets (admin) ───────────────────────────────────────────────────
    def list_widgets(self) -> list[dict]:
        resp = self._client.get(f"{self.base_url}/v1/admin/widgets", headers=self._headers())
        self._raise(resp)
        return resp.json()

    def create_widget(self, payload: dict) -> dict:
        resp = self._client.post(
            f"{self.base_url}/v1/admin/widgets",
            json=payload,
            headers=self._headers({"Content-Type": "application/json"}),
        )
        self._raise(resp)
        return resp.json()

    def update_widget(self, widget_id: str, payload: dict) -> dict:
        resp = self._client.patch(
            f"{self.base_url}/v1/admin/widgets/{widget_id}",
            json=payload,
            headers=self._headers({"Content-Type": "application/json"}),
        )
        self._raise(resp)
        return resp.json()

    def delete_widget(self, widget_id: str) -> None:
        resp = self._client.delete(
            f"{self.base_url}/v1/admin/widgets/{widget_id}", headers=self._headers()
        )
        self._raise(resp)
