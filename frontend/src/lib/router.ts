import { useEffect, useState } from "react";

const NAV_EVENT = "drflow:navigate";

export function getCurrentLocation(): { pathname: string; search: string } {
  return {
    pathname: window.location.pathname || "/",
    search: window.location.search || "",
  };
}

export function navigate(to: string, options?: { replace?: boolean }) {
  const target = to.startsWith("/") ? to : `/${to}`;
  if (options?.replace) {
    window.history.replaceState({}, "", target);
  } else {
    window.history.pushState({}, "", target);
  }
  window.dispatchEvent(new Event(NAV_EVENT));
}

export function useLocation(): { pathname: string; search: string } {
  const [loc, setLoc] = useState(getCurrentLocation);

  useEffect(() => {
    const sync = () => setLoc(getCurrentLocation());
    window.addEventListener("popstate", sync);
    window.addEventListener(NAV_EVENT, sync);
    return () => {
      window.removeEventListener("popstate", sync);
      window.removeEventListener(NAV_EVENT, sync);
    };
  }, []);

  return loc;
}
