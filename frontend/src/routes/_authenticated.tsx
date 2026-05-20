import { createRoute, Outlet, redirect } from "@tanstack/react-router";
import { rootRoute } from "./__root";

// Pathless layout route — guards all children behind auth check.
// beforeLoad runs before React renders, so we read localStorage directly.
export const authenticatedRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "_authenticated",
  beforeLoad: () => {
    if (!localStorage.getItem("access_token")) {
      throw redirect({ to: "/login" });
    }
  },
  component: () => <Outlet />,
});
