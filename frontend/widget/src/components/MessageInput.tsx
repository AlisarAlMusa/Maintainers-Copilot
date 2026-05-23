import { useRef, useState, type KeyboardEvent } from "react";

interface Props {
  onSend: (text: string) => void;
  disabled: boolean;
  placeholder?: string;
}

export function MessageInput({ onSend, disabled, placeholder }: Props) {
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  function send() {
    const text = value.trim();
    if (!text || disabled) return;
    onSend(text);
    setValue("");
    if (ref.current) ref.current.style.height = "36px";
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  function autoresize() {
    const el = ref.current;
    if (!el) return;
    el.style.height = "36px";
    el.style.height = Math.min(el.scrollHeight, 96) + "px";
  }

  return (
    <div className="mc-widget-input-row">
      <textarea
        ref={ref}
        className="mc-widget-input"
        placeholder={placeholder ?? "Ask anything..."}
        value={value}
        onChange={(e) => { setValue(e.target.value); autoresize(); }}
        onKeyDown={onKey}
        disabled={disabled}
        rows={1}
      />
      <button
        className="mc-widget-send"
        onClick={send}
        disabled={disabled || !value.trim()}
        aria-label="Send message"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
          <line x1="22" y1="2" x2="11" y2="13" />
          <polygon points="22 2 15 22 11 13 2 9 22 2" />
        </svg>
      </button>
    </div>
  );
}
