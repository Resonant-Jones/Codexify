import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { injectCssVars } from "../../src/theme"
import { browserSurface, fitPopupToVisualViewport } from "./browserPlatform"
import { SidePanelApp } from "./SidePanelApp"
import "./sidepanel.css"

injectCssVars()
if (browserSurface() === "popup") fitPopupToVisualViewport(window)

const root = document.getElementById("root")
if (!root) {
  throw new Error("Codexify side-panel root is missing.")
}

createRoot(root).render(
  <StrictMode>
    <SidePanelApp />
  </StrictMode>,
)
