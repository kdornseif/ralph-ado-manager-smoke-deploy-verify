import { Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import HomePage from "./pages/HomePage";
import SettingsPage from "./pages/SettingsPage";
import NewChangeSetPage from "./pages/NewChangeSetPage";
import ChangeCatalogPage from "./pages/ChangeCatalogPage";
import ChangeSetDetailPage from "./pages/ChangeSetDetailPage";
import NotificationsPage from "./pages/NotificationsPage";
import SubscriptionsPage from "./pages/SubscriptionsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/change-sets" element={<ChangeCatalogPage />} />
        <Route path="/change-sets/new" element={<NewChangeSetPage />} />
        <Route path="/change-sets/:id" element={<ChangeSetDetailPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/subscriptions" element={<SubscriptionsPage />} />
      </Route>
    </Routes>
  );
}
