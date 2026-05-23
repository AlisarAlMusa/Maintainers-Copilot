import { useCallback, useEffect, useState } from "react";
import { WidgetApiClient } from "./api/client";
import type { Message, WidgetConfig } from "./api/types";
import { ChatBubble } from "./components/ChatBubble";
import { ChatPanel } from "./components/ChatPanel";

function uid(): string {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}

/**
 * Tell the parent window (host page) to resize the iframe wrapping us.
 * Sizes match the CSS — keep them in sync.
 */
function postSize(open: boolean) {
  const size = open
    ? { width: 504, height: 664, type: "mc-resize" as const }
    : { width: 80, height: 80, type: "mc-resize" as const };
  try {
    window.parent.postMessage(size, "*");
  } catch {
    /* swallow — host frame may not exist in dev */
  }
}

interface Props {
  apiBase: string;
  widgetId: string;
}

export default function App({ apiBase, widgetId }: Props) {
  const [open, setOpen] = useState(false);
  const [config, setConfig] = useState<WidgetConfig | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);

  const client = new WidgetApiClient(apiBase, widgetId);

  useEffect(() => {
    let mounted = true;
    client.fetchConfig()
      .then((c) => { if (mounted) setConfig(c); })
      .catch((e) => { if (mounted) setConfigError(e.message || "Failed to load widget."); });
    return () => { mounted = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    postSize(open);
  }, [open]);

  const handleSend = useCallback(async (text: string) => {
    setError(null);
    const userMsg: Message = { id: uid(), role: "user", content: text };
    setMessages((m) => [...m, userMsg]);
    setPending(true);
    try {
      const resp = await client.sendMessage(text, conversationId);
      setConversationId(resp.conversation_id);
      setMessages((m) => [...m, {
        id: uid(),
        role: "assistant",
        content: resp.answer,
        tools_used: resp.tools_used,
      }]);
    } catch (e: any) {
      setError(e.message || "Something went wrong.");
    } finally {
      setPending(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  if (configError) {
    return (
      <div style={{ padding: 12, fontSize: 12, color: "#F85149" }}>
        Widget unavailable: {configError}
      </div>
    );
  }
  if (!config) {
    return null; // still loading; bubble appears once config arrives
  }

  if (!open) {
    return <ChatBubble themeColor={config.theme_color} onClick={() => setOpen(true)} />;
  }

  return (
    <ChatPanel
      config={config}
      messages={messages}
      pending={pending}
      error={error}
      onSend={handleSend}
      onClose={() => setOpen(false)}
    />
  );
}
