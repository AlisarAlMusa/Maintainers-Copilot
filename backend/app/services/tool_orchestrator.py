"""Single-LLM tool-calling loop.

The orchestrator sends the conversation to Azure OpenAI, executes any tool calls
the model requests, feeds results back, and repeats until the model produces a
final text answer (or the iteration cap is hit).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import structlog
from openai import AsyncAzureOpenAI
from opentelemetry import trace

from app.infra.config import Settings
from app.infra.redaction import redact
from app.tools import classify_issue, extract_entities, rag_search, summarize_issue, write_memory
from app.tools.context import ToolContext

log = structlog.get_logger(__name__)
tracer = trace.get_tracer(__name__)

_MAX_ITERATIONS = 5
_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
_ANALYSIS_TOOLS = {"classify_issue", "extract_entities", "summarize_issue"}

_ALL_TOOLS = [
    classify_issue,
    extract_entities,
    summarize_issue,
    rag_search,
    write_memory,
]

_TOOL_MAP = {mod.TOOL_DEFINITION["function"]["name"]: mod for mod in _ALL_TOOLS}
_ARGS_MODELS = {
    "classify_issue": classify_issue.ClassifyArgs,
    "extract_entities": extract_entities.NerArgs,
    "summarize_issue": summarize_issue.SummarizeArgs,
    "rag_search": rag_search.RagArgs,
    "write_memory": write_memory.WriteMemoryArgs,
}


@dataclass
class OrchestratorResult:
    answer: str
    tools_used: list[str] = field(default_factory=list)
    trace_id: str | None = None


class ToolOrchestrator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = AsyncAzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint or "",
            api_key=settings.azure_openai_api_key or "",
            api_version=settings.azure_openai_api_version or "2024-02-01",
        )
        self._deployment = settings.azure_openai_chat_deployment or ""
        self._grounding_rag = (_PROMPTS_DIR / "grounding_rag.md").read_text(encoding="utf-8")
        self._grounding_analysis = (_PROMPTS_DIR / "grounding_analysis.md").read_text(encoding="utf-8")
        self._grounding_combined = (_PROMPTS_DIR / "grounding_combined.md").read_text(encoding="utf-8")

    def _grounding_prompt(self, tools_used: list[str]) -> str | None:
        has_rag = "rag_search" in tools_used
        has_analysis = bool(_ANALYSIS_TOOLS & set(tools_used))
        if has_rag and has_analysis:
            return self._grounding_combined
        if has_rag:
            return self._grounding_rag
        if has_analysis:
            return self._grounding_analysis
        return None

    async def run(
        self,
        messages: list[dict],
        context: ToolContext,
    ) -> OrchestratorResult:
        tools_used: list[str] = []
        span_ctx = trace.get_current_span().get_span_context()
        trace_id = format(span_ctx.trace_id, "032x") if span_ctx.is_valid else None

        tool_definitions = [mod.TOOL_DEFINITION for mod in _ALL_TOOLS]
        working_messages = list(messages)

        for iteration in range(_MAX_ITERATIONS):
            with tracer.start_as_current_span("llm_call") as span:
                span.set_attribute("iteration", iteration)
                span.set_attribute("model", self._deployment)

                response = await self._client.chat.completions.create(
                    model=self._deployment,
                    messages=working_messages,  # type: ignore[arg-type]
                    tools=tool_definitions,  # type: ignore[arg-type]
                    tool_choice="auto",
                )

                choice = response.choices[0]
                msg = choice.message

                span.set_attribute("finish_reason", choice.finish_reason or "")
                if response.usage:
                    span.set_attribute("prompt_tokens", response.usage.prompt_tokens)
                    span.set_attribute("completion_tokens", response.usage.completion_tokens)

            if not msg.tool_calls:
                # Model produced a final answer
                return OrchestratorResult(
                    answer=msg.content or "",
                    tools_used=tools_used,
                    trace_id=trace_id,
                )

            # Append assistant's tool-call message
            working_messages.append(msg.model_dump(exclude_none=True))

            # Execute each tool call
            for tool_call in msg.tool_calls:
                tool_name = tool_call.function.name
                tools_used.append(tool_name)

                with tracer.start_as_current_span("tool_call") as span:
                    span.set_attribute("tool", tool_name)

                    try:
                        raw_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        raw_args = {}

                    # Redact args before logging / tracing
                    span.set_attribute("args", redact(json.dumps(raw_args)))

                    tool_module = _TOOL_MAP.get(tool_name)
                    if tool_module is None:
                        result_content = f"[tool_error] unknown tool: {tool_name}"
                    else:
                        args_model = _ARGS_MODELS[tool_name]
                        try:
                            parsed_args = args_model(**raw_args)
                        except Exception as exc:
                            result_content = f"[tool_error] invalid args for {tool_name}: {exc}"
                        else:
                            result_content = await tool_module.execute(parsed_args, context)

                    span.set_attribute("result_preview", redact(result_content[:200]))
                    log.info(
                        "tool.executed",
                        tool=tool_name,
                        result_preview=redact(result_content[:100]),
                    )

                # Append tool result
                working_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result_content,
                    }
                )

            # Inject (or replace) a grounding system message after all tool results
            # so the next LLM call receives answer-composition instructions tailored
            # to which tools ran. Placed at the end so it reads as the freshest
            # instruction. Any previously injected grounding is removed first to
            # avoid duplicates across multi-iteration tool-call sequences.
            grounding = self._grounding_prompt(tools_used)
            if grounding:
                working_messages = [
                    m for m in working_messages
                    if not (m.get("role") == "system" and m.get("content") in (
                        self._grounding_rag, self._grounding_analysis, self._grounding_combined
                    ))
                ]
                working_messages.append({"role": "system", "content": grounding})

        # Iteration cap hit — return whatever the last assistant message said
        last_answer = next(
            (m.get("content", "") for m in reversed(working_messages) if m.get("role") == "assistant"),
            "I was unable to complete the request within the allowed steps.",
        )
        log.warning("orchestrator.iteration_cap_hit", tools_used=tools_used)
        return OrchestratorResult(
            answer=last_answer or "Unable to complete the request.",
            tools_used=tools_used,
            trace_id=trace_id,
        )
