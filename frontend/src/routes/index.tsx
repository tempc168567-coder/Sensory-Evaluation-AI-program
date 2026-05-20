import { createRoute, redirect } from "@tanstack/react-router";
import { rootRoute } from "./__root";

export const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  beforeLoad: () => {
    const dest = localStorage.getItem("access_token") ? "/dashboard" : "/login";
    throw redirect({ to: dest });
  },
});
