/**
 * Maintainer's Copilot — widget loader.
 *
 * Embed on any host page:
 *
 *   <script src="https://your-widget-host/widget-loader.js"
 *           data-widget-id="wid_xxxxxxxxxxxx"
 *           data-api-base="https://your-api-host"
 *           defer></script>
 *
 * The loader injects a 56x56 iframe that grows to 384x544 when opened. The
 * iframe React app sends `postMessage({type:'mc-resize',width,height})` and
 * this loader resizes the iframe in response.
 */
(function () {
  "use strict";
  if (window.__mcWidgetLoaded) return;
  window.__mcWidgetLoaded = true;

  var script = document.currentScript;
  var widgetId = script && script.getAttribute("data-widget-id");
  if (!widgetId) {
    console.error("[mc-widget] missing data-widget-id");
    return;
  }
  var apiBase = (script && script.getAttribute("data-api-base")) || window.location.origin;
  // Where the widget bundle is hosted — same origin as this loader script.
  var widgetHost = script.src.replace(/\/widget-loader\.js.*$/, "");

  var iframe = document.createElement("iframe");
  iframe.id = "mc-widget-iframe";
  iframe.title = "Maintainer's Copilot";
  iframe.src =
    widgetHost +
    "/?widget_id=" +
    encodeURIComponent(widgetId) +
    "&api_base=" +
    encodeURIComponent(apiBase);
  iframe.style.cssText = [
    "position:fixed",
    "bottom:12px",
    "right:12px",
    "width:80px",
    "height:80px",
    "border:none",
    "background:transparent",
    "z-index:2147483647",
    "color-scheme:normal",
    "transition:width 250ms ease, height 250ms ease",
  ].join(";");
  iframe.allow = "clipboard-write";

  function attach() {
    document.body.appendChild(iframe);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", attach);
  } else {
    attach();
  }

  window.addEventListener("message", function (event) {
    var data = event.data;
    if (!data || data.type !== "mc-resize") return;
    if (typeof data.width === "number") iframe.style.width = data.width + "px";
    if (typeof data.height === "number") iframe.style.height = data.height + "px";
  });
})();
