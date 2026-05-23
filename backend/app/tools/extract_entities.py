"""Tool: extract_entities — extract technical entities from issue text."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.tools import ToolNerRequest
from app.tools.context import ToolContext

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "extract_entities",
        "description": (
            "Extract technical entities from issue text: libraries, file paths, "
            "functions, error types, versions, OS/runtime names, and commands."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The issue or comment text to analyse"},
            },
            "required": ["text"],
        },
    },
}


class NerArgs(BaseModel):
    text: str = Field(min_length=1)


async def execute(args: NerArgs, ctx: ToolContext) -> str:
    try:
        resp = await ctx.model_server_client.extract_entities(ToolNerRequest(text=args.text))
        if not resp.entities:
            return "No technical entities found."
        ctx.artifacts["entities"] = [
            {"text": e.text, "label": e.label, "start": e.start, "end": e.end}
            for e in resp.entities
        ]
        lines = [f"- {e.text} ({e.label})" for e in resp.entities]
        return "Entities:\n" + "\n".join(lines)
    except Exception as exc:
        return f"[tool_error] extract_entities failed: {exc}"
