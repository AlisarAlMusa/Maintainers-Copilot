import { useEffect, useRef } from "react";
import type { Message, WidgetConfig } from "../api/types";
import { MessageInput } from "./MessageInput";
import { MessageItem } from "./MessageItem";
import { TypingIndicator } from "./TypingIndicator";

interface Props {
  config: WidgetConfig;
  messages: Message[];
  pending: boolean;
  error: string | null;
  onSend: (text: string) => void;
  onClose: () => void;
}

export function ChatPanel({ config, messages, pending, error, onSend, onClose }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, pending]);

  return (
    <div
      className="mc-widget-panel"
      style={{ borderColor: config.theme_color + "33" }}
    >
      <div
        className="mc-widget-header"
        style={{ borderBottomColor: config.theme_color + "33" }}
      >
        <div className="mc-widget-header-title">
          <span
            className="mc-widget-header-dot"
            style={{ background: config.theme_color, boxShadow: `0 0 6px ${config.theme_color}` }}
          />
          {config.name}
        </div>
        <button className="mc-widget-close" onClick={onClose} aria-label="Close">×</button>
      </div>

      <div className="mc-widget-messages" ref={scrollRef}>
        {messages.length === 0 && config.greeting && (
          <div className="mc-widget-greeting">{config.greeting}</div>
        )}
        {messages.map((m) => <MessageItem key={m.id} message={m} />)}
        {pending && <TypingIndicator />}
        {error && <div className="mc-widget-error">{error}</div>}
      </div>

      <MessageInput
        onSend={onSend}
        disabled={pending}
        placeholder="Ask anything…"
      />
      <div className="mc-widget-footer">
        Powered by Maintainer's Copilot
      </div>
    </div>
  );
}
