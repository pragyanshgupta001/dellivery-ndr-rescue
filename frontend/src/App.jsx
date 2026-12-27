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
import ConversationPage from "./pages/ConversationPage";
import ShipmentTimelinePage from "./pages/ShipmentTimelinePage";

import CustomerChatPage from "./pages/CustomerChatPage";

import BrandSettingsPage from "./pages/BrandSettingsPage";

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

          <Route
            path="conversations/:id"
            element={<ConversationPage />}
          />

          <Route
            path="shipments/:id/timeline"
            element={<ShipmentTimelinePage />}
          />

          <Route
            path="brands"
            element={<BrandSettingsPage />}
          />
        </Route>
      </Route>

      <Route
        path="/chat/:id"
        element={<CustomerChatPage />}
      />
      
      <Route
        path="*"
        element={
          <Navigate to="/ops" replace />
        }
      />
    </Routes>
  );
}