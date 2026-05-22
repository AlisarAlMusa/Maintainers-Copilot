from __future__ import annotations

import asyncio
import json
from contextvars import ContextVar
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

import structlog

log = structlog.get_logger(__name__)

# Per-request buffer — automatically scoped to the async task (one per request)
_request_events: ContextVar[list[dict] | None] = ContextVar("_span_log_events", default=None)


def init_request() -> None:
    """Initialize an empty event buffer for the current request."""
    _request_events.set([])


def collect_processor(logger: Any, method: str, event_dict: dict) -> dict:
    """Structlog processor: appends each fully-formed log event to the per-request buffer.

    Runs after merge_contextvars + add_log_level + TimeStamper so every collected
    event already has trace_id, level, and timestamp resolved.
    Is a no-op when no request buffer is active (startup logs, background tasks).
    """
    buf = _request_events.get(None)
    if buf is not None:
        buf.append(dict(event_dict))
    return event_dict


class SpanLogger:
    """Collects all structlog events for a request and writes them as a JSONL
    file to MinIO at the end of the request.

    Key layout:  logs/{YYYY}/{MM}/{DD}/{trace_id}.jsonl
    Each line is one structlog event (same JSON that goes to stdout).
    """

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
    ) -> None:
        from minio import Minio

        self._client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)
        self._bucket = bucket
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)
            log.info("span_logger.bucket_created", bucket=self._bucket)

    def _write(self, key: str, content: bytes) -> None:
        self._client.put_object(
            self._bucket,
            key,
            BytesIO(content),
            length=len(content),
            content_type="application/x-ndjson",
        )

    async def flush(self, trace_id: str) -> None:
        """Write all buffered events for the current request to MinIO as JSONL."""
        buf = _request_events.get(None)
        if not buf:
            return

        now = datetime.now(timezone.utc)
        key = f"logs/{now.year}/{now.month:02d}/{now.day:02d}/{trace_id}.jsonl"
        content = ("\n".join(json.dumps(e, default=str) for e in buf) + "\n").encode()

        try:
            await asyncio.to_thread(self._write, key, content)
            log.info("span_logger.flushed", key=key, events=len(buf))
        except Exception as exc:
            log.warning("span_logger.flush_failed", error=str(exc), trace_id=trace_id)
        finally:
            _request_events.set(None)
