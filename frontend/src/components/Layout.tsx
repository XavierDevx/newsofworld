import { useEffect, useRef } from "react";
import { NavLink, Outlet, Link, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { ErrorBoundary } from "./ErrorBoundary";
import { Footer } from "./Footer";
import { Logo } from "./Logo";
import { SearchBox } from "./SearchBox";
import { ThemeButton } from "./ThemeButton";
import { WeatherChip } from "./WeatherChip";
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

/** Lists and the story use a wide screen (see DESIGN.md 4); reading and settings keep the reading measure. */
function layoutOf(raw: string): "entry" | "list" | "story" | "context" | undefined {
  const pathname = raw.length > 1 ? raw.replace(/\/+$/, "") : raw;
  if (pathname === "/") return "entry";
  if (/^\/context\/[^/]+$/.test(pathname)) return "context";
  if (pathname === "/digest" || pathname === "/sources") return "list";
  if (/^\/story\/[^/]+$/.test(pathname)) return "story"; // a longer address is an unknown page
  return undefined;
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
            <nav className="nav" aria-label={t("navLabel")}>
              <NavLink to="/" end>
                {t("navHome")}
              </NavLink>
              <NavLink to="/digest">{t("navDigest")}</NavLink>
              <NavLink to="/context">{t("navContext")}</NavLink>
              <NavLink to="/settings">{t("navSettings")}</NavLink>
            </nav>
            <WeatherChip where="header" />
            <ThemeButton />
          </div>
        </header>
        <aside className="weather-strip" aria-label={t("weatherTitle")}>
          <WeatherChip where="strip" />
        </aside>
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
