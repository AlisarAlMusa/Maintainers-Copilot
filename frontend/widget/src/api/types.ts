export interface WidgetConfig {
  public_widget_id: string;
  name: string;
  greeting: string | null;
  theme_color: string;
  position: "bottom-right" | "bottom-left" | "top-right" | "top-left";
  enabled_tools: string[];
}

export interface ChatResponse {
  conversation_id: string;
  answer: string;
  tools_used: string[];
  trace_id: string | null;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  tools_used?: string[];
  pending?: boolean;
}
