import { useEffect, useRef } from "react";
import { Outlet, Link, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { ErrorBoundary } from "./ErrorBoundary";
import { Footer } from "./Footer";
import { LangButton } from "./LangButton";
import { Logo } from "./Logo";
import { SearchBox } from "./SearchBox";
import { ThemeButton } from "./ThemeButton";
import { WeatherProvider } from "../weatherContext";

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

/** The entry screen, the profiles and a dossier use a wide screen (DESIGN.md 4); settings keep the measure. */
function layoutOf(raw: string): "entry" | "list" | "context" | undefined {
  const pathname = raw.length > 1 ? raw.replace(/\/+$/, "") : raw;
  if (pathname === "/") return "entry";
  if (/^\/context\/[^/]+$/.test(pathname)) return "context";
  return pathname === "/sources" ? "list" : undefined;
}

function Gear() {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
      <circle cx="10" cy="10" r="2.6" />
      <circle cx="10" cy="10" r="5.6" />
      <path d="M10 2v2.4M10 15.6V18M2 10h2.4M15.6 10H18M4.3 4.3 6 6M14 14l1.7 1.7M4.3 15.7 6 14M14 6l1.7-1.7" />
    </svg>
  );
}

export function Layout() {
  const { t } = useI18n();
  const { pathname, search } = useLocation();
  const layout = layoutOf(pathname);
  return (
    <WeatherProvider>
      <div className="app">
        <a className="skip" href="#content">
          {t("skip")}
        </a>
        <header className="header">
          <div className="header-inner">
            <Link className="logo" to="/" aria-label="NOW">
              <Logo />
              <Logo mark />
            </Link>
            {pathname === "/" ? <SearchBox /> : null}
            <div className="header-actions">
              <LangButton />
              <ThemeButton />
              <Link className="settings-link" to="/settings" aria-label={t("navSettings")}>
                <Gear />
              </Link>
            </div>
          </div>
        </header>
        <RouteChange />
        <main id="content" className="page" tabIndex={-1} data-layout={layout}>
          <ErrorBoundary key={pathname} resetKey={search}>
            <Outlet />
          </ErrorBoundary>
        </main>
        <Footer />
      </div>
    </WeatherProvider>
  );
}
