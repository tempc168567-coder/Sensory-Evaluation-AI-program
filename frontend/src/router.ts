import { createRouter } from "@tanstack/react-router";
import { rootRoute } from "./routes/__root";
import { indexRoute } from "./routes/index";
import { loginRoute } from "./routes/login";
import { authenticatedRoute } from "./routes/_authenticated";
import { dashboardRoute } from "./routes/dashboard";
import { studiesIndexRoute } from "./routes/studies/index";
import { studyEditorRoute } from "./routes/studies/$studyId";
import { panelistsRoute } from "./routes/panelists";
import { lexiconsRoute } from "./routes/lexicons";
import { reportTemplatesRoute } from "./routes/report-templates";

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  authenticatedRoute.addChildren([
    dashboardRoute,
    studiesIndexRoute,
    studyEditorRoute,
    panelistsRoute,
    lexiconsRoute,
    reportTemplatesRoute,
  ]),
]);

export const router = createRouter({
  routeTree,
  defaultPreload: "intent",
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
