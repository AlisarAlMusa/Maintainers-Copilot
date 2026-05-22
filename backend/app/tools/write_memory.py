"""Tool: write_memory — persist an insight to long-term memory.

This is the ONLY mechanism for writing long-term memory. The LLM must call this
tool explicitly; there are no automatic background writes.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.tools.context import ToolContext

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "write_memory",
        "description": (
            "Persist an important insight or maintainer note to long-term memory so it can be "
            "recalled in future conversations. Only call this when the user explicitly asks "
            "to remember something."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "The insight or note to remember",
                },
            },
            "required": ["content"],
        },
    },
}


class WriteMemoryArgs(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


async def execute(args: WriteMemoryArgs, ctx: ToolContext) -> str:
    try:
        mem = await ctx.memory_service.write_long_term(
            owner_id=ctx.owner_id,
            content=args.content,
            session=ctx.db_session,
            source_conversation_id=ctx.conversation_id,
        )
        return f"Memory saved (id: {mem.id})."
    except Exception as exc:
        return f"[tool_error] write_memory failed: {exc}"
