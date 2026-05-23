import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles/widget.css";

// Read widget_id and api_base from URL query params (set by the loader script)
const params = new URLSearchParams(window.location.search);
const widgetId = params.get("widget_id") || "";
const apiBase = params.get("api_base") || window.location.origin;

const root = document.getElementById("mc-widget-root");
if (root) {
  ReactDOM.createRoot(root).render(
    <React.StrictMode>
      <App apiBase={apiBase} widgetId={widgetId} />
    </React.StrictMode>,
  );
}
