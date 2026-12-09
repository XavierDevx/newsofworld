import { useEffect, useRef } from "react";
import { NavLink, Outlet, Link, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { ErrorBoundary } from "./ErrorBoundary";
import { Logo } from "./Logo";

/** On a route change: back to the top and focus on the page, so keyboard and screen-reader users start there. */
function RouteChange() {
  const { pathname } = useLocation();
  const first = useRef(true);
  useEffect(() => {
    window.scrollTo(0, 0);
    if (first.current) {
      first.current = false;
      return;
    }
    document.getElementById("content")?.focus({ preventScroll: true });
  }, [pathname]);
  return null;
}

export function Layout() {
  const { t } = useI18n();
  const { pathname, search } = useLocation();
  return (
    <>
      <a className="skip" href="#content">
        {t("skip")}
      </a>
      <header className="header">
        <div className="header-inner">
          <Link className="logo" to="/" aria-label="NOW">
            <Logo />
          </Link>
          <nav className="nav" aria-label={t("navLabel")}>
            <NavLink to="/" end>
              {t("navDigest")}
            </NavLink>
            <NavLink to="/stories">{t("navStories")}</NavLink>
            <NavLink to="/sources">{t("navSources")}</NavLink>
            <NavLink to="/settings">{t("navSettings")}</NavLink>
          </nav>
        </div>
      </header>
      <RouteChange />
      <main id="content" className="page" tabIndex={-1}>
        <ErrorBoundary key={pathname + search}>
          <Outlet />
        </ErrorBoundary>
      </main>
    </>
  );
}
