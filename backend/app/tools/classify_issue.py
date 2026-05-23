"""Tool: classify_issue — classify a GitHub issue into bug/feature/docs/question."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.tools import ToolClassifyRequest
from app.tools.context import ToolContext

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "classify_issue",
        "description": (
            "Classify a GitHub issue as one of: bug, feature, docs, or question. "
            "Returns the label with a confidence score."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Issue title"},
                "body": {"type": "string", "description": "Issue body text"},
            },
            "required": ["title", "body"],
        },
    },
}


class ClassifyArgs(BaseModel):
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)


async def execute(args: ClassifyArgs, ctx: ToolContext) -> str:
    try:
        resp = await ctx.model_server_client.classify(
            ToolClassifyRequest(title=args.title, body=args.body)
        )
        ctx.artifacts["classification"] = {
            "label": resp.label,
            "confidence": resp.confidence,
            "model_name": resp.model_name,
        }
        return (
            f"Label: {resp.label} (confidence: {resp.confidence:.2f}, model: {resp.model_name})"
        )
    except Exception as exc:
        return f"[tool_error] classify_issue failed: {exc}"
