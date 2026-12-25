import { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import WorkspaceLayout from "./components/Navbar.jsx";
import "./styles/tokens.css";
import "./styles/global.css";

const DashboardPage = lazy(() => import("./pages/DashboardPage.jsx"));
const ImportPage = lazy(() => import("./pages/ImportPage.jsx"));
const LoginPage = lazy(() => import("./pages/LoginPage.jsx"));
const AlertsPage = lazy(() => import("./pages/AlertsPage.jsx"));
const AlertDetailsPage = lazy(() => import("./pages/AlertDetailsPage.jsx"));
function LegacyRedirect() {
  const { hash } = useLocation();
  const [page, query] = hash.slice(1).split("?");
  const path =
    page === "import"
      ? "/imports"
      : page === "alertes"
        ? "/alertes"
        : /^detail\/\d+$/.test(page)
          ? "/alertes/" + page.slice(7)
          : "/tableau-de-bord";
  return <Navigate replace to={{ pathname: path, search: query }} />;
}
createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <Suspense fallback={<div role="status">Chargement…</div>}>
      <Routes>
        <Route path="/connexion" element={<LoginPage />} />
        <Route element={<WorkspaceLayout />}>
          <Route path="/tableau-de-bord" element={<DashboardPage />} />
          <Route path="/imports" element={<ImportPage />} />
          <Route path="/alertes" element={<AlertsPage />} />
          <Route path="/alertes/:id" element={<AlertDetailsPage />} />
        </Route>
        <Route path="*" element={<LegacyRedirect />} />
      </Routes>
    </Suspense>
  </BrowserRouter>,
);
