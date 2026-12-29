import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "./App";
import { applyTheme, readTheme } from "./hooks/useTheme";
// Self-hosted (SIL Open Font License): the console must look the same without internet access.
import "@fontsource-variable/inter/wght.css";
import "@fontsource-variable/jetbrains-mono/wght.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/layout.css";
import "./styles/components.css";
import "./styles/pages.css";
import "./styles/console.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

// The theme goes on <html> before the first paint.
applyTheme(readTheme());

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
