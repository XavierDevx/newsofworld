import { useEffect } from "react";
import { NavLink, Outlet, Link, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { Logo } from "./Logo";

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export function Layout() {
  const { t } = useI18n();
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
      <ScrollToTop />
      <main id="content" className="page" tabIndex={-1}>
        <Outlet />
      </main>
    </>
  );
}
