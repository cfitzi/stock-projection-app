import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "@/app/app";
import "@/app/app.css";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("index.html has no #root element to mount the app into");
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
