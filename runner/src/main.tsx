import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import PortalApp from "./PortalApp";

if ("serviceWorker" in navigator) {
  navigator.serviceWorker
    .register("/run/sw.js", { scope: "/run/" })
    .then((reg) => {
      // Check for a new SW version every 60 min (tablets rarely restart)
      setInterval(() => reg.update(), 60 * 60 * 1000);
    })
    .catch(console.error);

  // When a new SW activates (via skipWaiting), reload to use fresh assets.
  // Guard against the very first install where there is no previous controller.
  let firstController = true;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (firstController) { firstController = false; return; }
    window.location.reload();
  });
}

const params = new URLSearchParams(window.location.search);
const portalToken = params.get("portal");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {portalToken ? <PortalApp portalToken={portalToken} /> : <App />}
  </StrictMode>
);
