"""Tool: summarize_issue — produce a concise summary of a long issue thread."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.tools import ToolSummaryRequest
from app.tools.context import ToolContext

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "summarize_issue",
        "description": (
            "Produce a concise summary of a GitHub issue or comment thread. "
            "Identifies the root problem, reproduction signal, and requested action."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The issue body or thread text to summarise"},
                "max_sentences": {
                    "type": "integer",
                    "description": "Maximum number of sentences (1-10)",
                    "default": 3,
                },
            },
            "required": ["text"],
        },
    },
}


class SummarizeArgs(BaseModel):
    text: str = Field(min_length=1)
    max_sentences: int = Field(default=3, ge=1, le=10)


async def execute(args: SummarizeArgs, ctx: ToolContext) -> str:
    try:
        resp = await ctx.model_server_client.summarize(
            ToolSummaryRequest(text=args.text, max_sentences=args.max_sentences)
        )
        return f"Summary:\n{resp.summary}"
    except Exception as exc:
        return f"[tool_error] summarize_issue failed: {exc}"
