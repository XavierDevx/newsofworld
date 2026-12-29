import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { NotFound } from "./components/NotFound";
import { ContextPage } from "./pages/ContextPage";
import { EntryPage } from "./pages/Entry";
import { SettingsPage } from "./pages/Settings";
import { SourcesPage } from "./pages/Sources";
import { useI18n } from "./i18n";
import { useTitle } from "./useTitle";

function UnknownPage() {
  const { t } = useI18n();
  useTitle(t("notFoundTitle"));
  return <NotFound title={t("notFound")} hint={t("notFoundHint")} />;
}

/** Addresses of the removed screens: a saved link lands on what replaced them. */
const GONE = ["digest", "stories", "story/:id", "read"];

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<EntryPage />} />
        <Route path="context" element={<Navigate to="/?c=eventos" replace />} />
        <Route path="context/:id" element={<ContextPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="settings" element={<SettingsPage />} />
        {GONE.map((path) => (
          <Route key={path} path={path} element={<Navigate to="/" replace />} />
        ))}
        <Route path="*" element={<UnknownPage />} />
      </Route>
    </Routes>
  );
}
