import { useEffect, useState } from "react";
import api from "./services/api";
import "./App.css";

function App() {
  const [status, setStatus] = useState("checking");
  const [version, setVersion] = useState(null);

  useEffect(() => {
    async function checkBackend() {
      try {
        const response = await api.get("/health");

        setStatus(response.data.status);
        setVersion(response.data.version);
      } catch {
        setStatus("offline");
      }
    }

    checkBackend();
  }, []);

  return (
    <main className="container">
      <h1>Dellivery NDR Rescue</h1>

      <p>AI-powered delivery recovery platform</p>

      <div className="status-card">
        <h2>System Status</h2>

        <p>
          Backend:{" "}
          <span className={status}>
            {status}
          </span>
        </p>

        {version && <p>API Version: {version}</p>}
      </div>
    </main>
  );
}

export default App;