import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { NotFound } from "./components/NotFound";
import { ContextList } from "./pages/ContextList";
import { ContextPage } from "./pages/ContextPage";
import { useI18n } from "./i18n";
import { ReaderPage } from "./pages/Reader";
import { EntryPage } from "./pages/Entry";
import { SettingsPage } from "./pages/Settings";
import { SourcesPage } from "./pages/Sources";
import { StoryPage } from "./pages/Story";
import { StoriesRedirect, StoryList } from "./pages/StoryList";
import { useTitle } from "./useTitle";

function UnknownPage() {
  const { t } = useI18n();
  useTitle(t("notFoundTitle"));
  return <NotFound title={t("notFound")} hint={t("notFoundHint")} />;
}

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<EntryPage />} />
        <Route path="digest" element={<StoryList />} />
        <Route path="stories" element={<StoriesRedirect />} />
        <Route path="story/:id" element={<StoryPage />} />
        <Route path="context" element={<ContextList />} />
        <Route path="context/:id" element={<ContextPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="read" element={<ReaderPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<UnknownPage />} />
      </Route>
    </Routes>
  );
}
