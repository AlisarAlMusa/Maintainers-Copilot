"""Premium dark theme + custom components CSS for the Streamlit app."""
from __future__ import annotations

import streamlit as st

THEME_CSS = """
<style>
  /* ── Global theme overrides ──────────────────────────────────────────── */
  :root {
    --mc-bg: #0D1117;
    --mc-surface: #161B22;
    --mc-surface-hi: #1C2128;
    --mc-border: #30363D;
    --mc-border-hi: #444C56;
    --mc-text: #E6EDF3;
    --mc-text-muted: #7D8590;
    --mc-blue: #2F81F7;
    --mc-blue-hi: #58A6FF;
    --mc-green: #3FB950;
    --mc-amber: #D29922;
    --mc-red: #F85149;
    --mc-mono: #F0883E;
    --mc-purple: #BC8CFF;
  }

  html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
    color: var(--mc-text) !important;
  }

  .stApp {
    background: linear-gradient(180deg, #0A0D12 0%, #0D1117 100%) !important;
  }

  /* Force readable text colors on Streamlit's native elements ─────────── */
  .stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown div,
  .stText, .stCaption, .stHeading, .stTitle,
  h1, h2, h3, h4, h5, h6, p, label, span, div {
    color: var(--mc-text);
  }
  label, .stCheckbox label, .stRadio label, .stSelectbox label,
  [data-testid="stWidgetLabel"], [data-testid="stMarkdownContainer"] p {
    color: var(--mc-text) !important;
  }
  .stCaption, [data-testid="stCaptionContainer"], small {
    color: var(--mc-text-muted) !important;
  }
  /* Tab + expander headers must be visible */
  .stTabs [data-baseweb="tab"] { color: var(--mc-text-muted) !important; }
  .stTabs [aria-selected="true"] { color: white !important; }
  details summary, .streamlit-expanderHeader { color: var(--mc-text) !important; }
  /* Toast & alerts */
  [data-baseweb="notification"] { color: var(--mc-text) !important; }
  /* Selectbox + multiselect dropdowns */
  [data-baseweb="select"] *, [data-baseweb="popover"] * { color: var(--mc-text) !important; }

  /* Sidebar */
  section[data-testid="stSidebar"] {
    background: var(--mc-surface) !important;
    border-right: 1px solid var(--mc-border) !important;
  }
  section[data-testid="stSidebar"] * {
    color: var(--mc-text);
  }

  /* Buttons */
  .stButton > button {
    background: var(--mc-blue);
    color: white;
    border: none;
    border-radius: 8px;
    font-weight: 500;
    padding: 8px 18px;
    transition: all 200ms ease-out;
  }
  .stButton > button:hover {
    background: var(--mc-blue-hi);
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(47, 129, 247, 0.3);
  }
  .stButton > button[kind="secondary"] {
    background: var(--mc-surface);
    color: var(--mc-text);
    border: 1px solid var(--mc-border);
  }
  .stButton > button[kind="secondary"]:hover {
    background: var(--mc-surface-hi);
    border-color: var(--mc-border-hi);
  }

  /* Inputs */
  input[type="text"], input[type="password"], input[type="email"], textarea {
    background-color: var(--mc-surface) !important;
    color: var(--mc-text) !important;
    border: 1px solid var(--mc-border) !important;
    border-radius: 8px !important;
  }
  input:focus, textarea:focus {
    border-color: var(--mc-blue) !important;
    box-shadow: 0 0 0 3px rgba(47, 129, 247, 0.15) !important;
  }

  /* Code blocks */
  code, pre, .stCodeBlock {
    font-family: 'JetBrains Mono', 'Menlo', monospace !important;
  }

  /* ── Chat bubbles ────────────────────────────────────────────────────── */
  .mc-msg {
    margin: 8px 0;
    padding: 12px 16px;
    border-radius: 12px;
    max-width: 85%;
    line-height: 1.55;
    animation: mc-msg-in 220ms ease-out;
  }
  @keyframes mc-msg-in {
    from { opacity: 0; transform: translateY(6px); }
    to   { opacity: 1; transform: translateY(0); }
  }
  .mc-msg-user {
    background: linear-gradient(135deg, #2F81F7 0%, #1F6FEB 100%);
    color: white;
    margin-left: auto;
    border-bottom-right-radius: 4px;
    box-shadow: 0 2px 8px rgba(47, 129, 247, 0.2);
  }
  .mc-msg-assistant {
    background: var(--mc-surface);
    color: var(--mc-text);
    border: 1px solid var(--mc-border);
    margin-right: auto;
    border-bottom-left-radius: 4px;
  }
  .mc-msg-meta {
    font-size: 11px;
    color: var(--mc-text-muted);
    margin-top: 4px;
    font-family: 'JetBrains Mono', monospace;
  }

  /* ── Tool badges ─────────────────────────────────────────────────────── */
  .mc-tool-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    margin: 2px 4px 2px 0;
    background: rgba(47, 129, 247, 0.12);
    border: 1px solid rgba(47, 129, 247, 0.4);
    color: var(--mc-blue-hi);
    border-radius: 999px;
    font-size: 12px;
    font-family: 'JetBrains Mono', monospace;
    font-weight: 500;
  }
  .mc-tool-badge::before {
    content: '';
    width: 6px;
    height: 6px;
    background: var(--mc-green);
    border-radius: 50%;
    animation: mc-pulse 1.4s ease-in-out infinite;
  }
  @keyframes mc-pulse {
    0%, 100% { opacity: 1; transform: scale(1); }
    50%      { opacity: 0.4; transform: scale(0.8); }
  }

  /* ── Entity pills ────────────────────────────────────────────────────── */
  .mc-entity {
    display: inline-block;
    padding: 3px 8px;
    margin: 2px;
    border-radius: 6px;
    font-size: 12px;
    font-family: 'JetBrains Mono', monospace;
    border: 1px solid;
  }
  .mc-entity-version  { background: rgba(47, 129, 247, 0.12); color: var(--mc-blue-hi); border-color: rgba(47, 129, 247, 0.4); }
  .mc-entity-api      { background: rgba(240, 136, 62, 0.12); color: var(--mc-mono); border-color: rgba(240, 136, 62, 0.4); }
  .mc-entity-error    { background: rgba(248, 81, 73, 0.12); color: var(--mc-red); border-color: rgba(248, 81, 73, 0.4); }
  .mc-entity-default  { background: rgba(125, 133, 144, 0.12); color: var(--mc-text-muted); border-color: var(--mc-border); }

  /* ── Confidence meter ────────────────────────────────────────────────── */
  .mc-conf-track {
    width: 100%;
    height: 6px;
    background: var(--mc-surface);
    border-radius: 3px;
    overflow: hidden;
    border: 1px solid var(--mc-border);
  }
  .mc-conf-fill {
    height: 100%;
    border-radius: 3px;
    transition: width 400ms ease-out;
  }
  .mc-conf-high { background: linear-gradient(90deg, #2EA043, #3FB950); }
  .mc-conf-mid  { background: linear-gradient(90deg, #BB8009, #D29922); }
  .mc-conf-low  { background: linear-gradient(90deg, #DA3633, #F85149); }

  /* ── Evidence chunk cards ────────────────────────────────────────────── */
  .mc-chunk {
    background: var(--mc-surface);
    border: 1px solid var(--mc-border);
    border-radius: 10px;
    padding: 12px 14px;
    margin: 8px 0;
    transition: all 200ms ease-out;
  }
  .mc-chunk:hover {
    border-color: var(--mc-blue);
    transform: translateY(-1px);
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
  }
  .mc-chunk-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }
  .mc-chunk-link {
    color: var(--mc-blue-hi);
    text-decoration: none;
    font-size: 13px;
    font-weight: 500;
    font-family: 'JetBrains Mono', monospace;
  }
  .mc-chunk-link:hover { text-decoration: underline; }
  .mc-chunk-preview {
    font-size: 12px;
    color: var(--mc-text-muted);
    line-height: 1.5;
    margin-top: 6px;
    max-height: 80px;
    overflow: hidden;
    position: relative;
  }
  .mc-chunk-preview::after {
    content: '';
    position: absolute;
    bottom: 0; left: 0; right: 0;
    height: 24px;
    background: linear-gradient(180deg, transparent, var(--mc-surface));
  }

  /* ── Label badges ────────────────────────────────────────────────────── */
  .mc-label {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    font-family: 'JetBrains Mono', monospace;
  }
  .mc-label-bug      { background: rgba(248, 81, 73, 0.15); color: var(--mc-red); }
  .mc-label-feature  { background: rgba(188, 140, 255, 0.15); color: var(--mc-purple); }
  .mc-label-docs     { background: rgba(47, 129, 247, 0.15); color: var(--mc-blue-hi); }
  .mc-label-question { background: rgba(210, 153, 34, 0.15); color: var(--mc-amber); }

  /* ── Login card ──────────────────────────────────────────────────────── */
  .mc-login-card {
    max-width: 420px;
    margin: 80px auto;
    background: var(--mc-surface);
    border: 1px solid var(--mc-border);
    border-radius: 16px;
    padding: 40px 36px;
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.4);
  }
  .mc-login-title {
    font-size: 28px;
    font-weight: 700;
    background: linear-gradient(135deg, #58A6FF 0%, #BC8CFF 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 8px;
  }
  .mc-login-subtitle {
    color: var(--mc-text-muted);
    font-size: 14px;
    margin-bottom: 32px;
  }

  /* ── Hide Streamlit chrome ───────────────────────────────────────────── */
  #MainMenu, header, footer { visibility: hidden; }
  .stDeployButton { display: none !important; }

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {
    background: var(--mc-surface);
    border-radius: 10px;
    padding: 4px;
    border: 1px solid var(--mc-border);
  }
  .stTabs [data-baseweb="tab"] {
    color: var(--mc-text-muted);
    background: transparent;
    border-radius: 8px;
  }
  .stTabs [aria-selected="true"] {
    background: var(--mc-blue) !important;
    color: white !important;
  }
</style>

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
"""


def inject_theme() -> None:
    """Inject the global dark theme. Call once per page at the top."""
    st.markdown(THEME_CSS, unsafe_allow_html=True)
