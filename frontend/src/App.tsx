import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { useI18n } from "./i18n";
import { ReaderPage } from "./pages/Reader";
import { HomePage } from "./pages/Home";
import { SettingsPage } from "./pages/Settings";
import { SourcesPage } from "./pages/Sources";
import { StoryPage } from "./pages/Story";
import { StoriesRedirect, StoryList } from "./pages/StoryList";

function NotFound() {
  const { t } = useI18n();
  return <h1 className="page-title">{t("notFound")}</h1>;
}

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="digest" element={<StoryList />} />
        <Route path="stories" element={<StoriesRedirect />} />
        <Route path="story/:id" element={<StoryPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="read" element={<ReaderPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
