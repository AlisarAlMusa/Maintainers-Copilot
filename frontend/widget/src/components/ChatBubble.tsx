interface Props {
  themeColor: string;
  onClick: () => void;
}

export function ChatBubble({ themeColor, onClick }: Props) {
  return (
    <button
      className="mc-widget-bubble"
      onClick={onClick}
      aria-label="Open chat"
      style={{
        background: `linear-gradient(135deg, ${themeColor} 0%, ${themeColor}cc 100%)`,
        boxShadow: `0 6px 20px ${themeColor}66`,
      }}
    >
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
      </svg>
    </button>
  );
}
