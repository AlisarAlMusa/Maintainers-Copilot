import type { Message } from "../api/types";

const TOOL_PRETTY: Record<string, string> = {
  classify_issue: "classify",
  extract_entities: "entities",
  summarize_issue: "summarize",
  rag_search: "rag",
  write_memory: "memory",
};

interface Props {
  message: Message;
}

export function MessageItem({ message }: Props) {
  const cls = message.role === "user"
    ? "mc-widget-msg mc-widget-msg-user"
    : "mc-widget-msg mc-widget-msg-assistant";

  return (
    <div className={cls}>
      <div style={{ whiteSpace: "pre-wrap" }}>{message.content}</div>
      {message.role === "assistant" && message.tools_used && message.tools_used.length > 0 && (
        <div className="mc-widget-tools">
          {message.tools_used.map((t) => (
            <span key={t} className="mc-widget-tool-badge">
              {TOOL_PRETTY[t] ?? t}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
