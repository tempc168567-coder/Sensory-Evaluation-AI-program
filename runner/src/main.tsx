import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import PortalApp from "./PortalApp";

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/run/sw.js", { scope: "/run/" }).catch(console.error);
}

const params = new URLSearchParams(window.location.search);
const portalToken = params.get("portal");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {portalToken ? <PortalApp portalToken={portalToken} /> : <App />}
  </StrictMode>
);
