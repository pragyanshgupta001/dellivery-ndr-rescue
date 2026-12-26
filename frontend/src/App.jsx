import {
  Routes,
  Route,
  Navigate,
} from "react-router-dom";

import RequireOps from "./auth/RequireOps";

import OpsLayout from "./layouts/OpsLayout";

import LoginPage from "./pages/LoginPage";
import OverviewPage from "./pages/OverviewPage";
import NdrQueuePage from "./pages/NdrQueuePage";

export default function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <Navigate to="/ops" replace />
        }
      />

      <Route
        path="/ops/login"
        element={<LoginPage />}
      />

      <Route element={<RequireOps />}>
        <Route
          path="/ops"
          element={<OpsLayout />}
        >
          <Route
            index
            element={<OverviewPage />}
          />

          <Route
            path="ndrs"
            element={<NdrQueuePage />}
          />
        </Route>
      </Route>

      <Route
        path="*"
        element={
          <Navigate to="/ops" replace />
        }
      />
    </Routes>
  );
}