import { useState } from "react";

import {
  Navigate,
  useLocation,
  useNavigate,
} from "react-router-dom";

import {
  PackageCheck,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";

import { useAuth } from "../auth/AuthContext";

export default function LoginPage() {
  const [accessToken, setAccessToken] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const {
    login,
    isAuthenticated,
  } = useAuth();

  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from;
  const destination =
    typeof from === "string" &&
    (
      from === "/ops" ||
      (
        from.startsWith("/ops/") &&
        !from.startsWith("/ops/login")
      )
    )
      ? from
      : "/ops";

  if (isAuthenticated) {
    return <Navigate to={destination} replace />;
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (loading) return;

    setLoading(true);
    setError("");

    try {
      await login(accessToken);

      setAccessToken("");

      navigate(destination, {
        replace: true,
      });
    } catch (error) {
      setError(
        error.message ||
          "Unable to sign in."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-brand">
        <div className="brand">
          <div className="brand-icon">
            <PackageCheck size={25} />
          </div>

          <div>
            <strong>Dellivery Rescue</strong>
            <span>NDR operations</span>
          </div>
        </div>

        <div className="login-brand-content">
          <h1>
            Recover deliveries.
            <br />
            Reduce returns.
          </h1>

          <p>
            Manage failed deliveries, multilingual
            customer conversations and recovery actions
            from one workspace.
          </p>
        </div>

        <div className="login-security">
          <ShieldCheck size={18} />
          Restricted operations access
        </div>
      </section>

      <section className="login-form-area">
        <form
          className="login-form"
          onSubmit={handleSubmit}
        >
          <h2>Operator sign in</h2>

          <p className="muted">
            Enter your assigned operations access token.
          </p>

          <label htmlFor="ops-token">
            Access token
          </label>

          <input
            id="ops-token"
            type="password"
            placeholder="Enter access token"
            value={accessToken}
            onChange={(event) =>
              setAccessToken(event.target.value)
            }
            autoComplete="off"
            required
            disabled={loading}
          />

          {error && (
            <div
              className="error-banner"
              role="alert"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            className="btn btn-primary"
            disabled={
              loading ||
              !accessToken.trim()
            }
          >
            {loading
              ? "Signing in..."
              : "Sign in"}

            <ArrowRight size={18} />
          </button>
        </form>
      </section>
    </main>
  );
}