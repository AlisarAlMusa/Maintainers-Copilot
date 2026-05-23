import type { ChatResponse, WidgetConfig } from "./types";

export class WidgetApiClient {
  constructor(
    private readonly apiBase: string,
    private readonly widgetId: string,
  ) {}

  async fetchConfig(): Promise<WidgetConfig> {
    const resp = await fetch(
      `${this.apiBase}/v1/widgets/${this.widgetId}/config`,
      { headers: { Accept: "application/json" } },
    );
    if (!resp.ok) {
      throw new Error(`Failed to load widget config (${resp.status})`);
    }
    return resp.json();
  }

  async sendMessage(message: string, conversationId: string | null): Promise<ChatResponse> {
    const resp = await fetch(
      `${this.apiBase}/v1/widgets/${this.widgetId}/chat`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          message,
          conversation_id: conversationId,
        }),
      },
    );
    if (!resp.ok) {
      const body = await resp.json().catch(() => ({}));
      const msg = body.error?.message || body.detail || `Request failed (${resp.status})`;
      throw new Error(msg);
    }
    return resp.json();
  }
}
