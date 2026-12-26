import {
  useState,
  useRef,
  useCallback,
} from "react";

import { useParams } from "react-router-dom";

import {
  PackageCheck,
  KeyRound,
  ArrowRight,
} from "lucide-react";

import { chatApi } from "../api/chat";

import CustomerChat
  from "../components/chat/CustomerChat";

function ChatSessionGate({ id }) {
  const [accessToken, setAccessToken] =
    useState("");

  const [session, setSession] =
    useState(null);

  const [error, setError] =
    useState("");

  const [loading, setLoading] =
    useState(false);

  const opening = useRef(false);

  const closeSession = useCallback(
    (reason = "") => {
      setSession(null);
      setAccessToken("");
      setError(reason);
    },
    []
  );

  async function handleSubmit(event) {
    event.preventDefault();

    const candidate = accessToken.trim();

    if (
      !candidate ||
      opening.current
    ) {
      return;
    }

    opening.current = true;
    setLoading(true);
    setError("");

    try {
      const data = await chatApi.getChat(
        candidate,
        id
      );

      if (
        String(data.conversation_id).toLowerCase()
        !== id.toLowerCase()
      ) {
        throw new Error(
          "Unexpected conversation response."
        );
      }

      setSession({
        token: candidate,

        // Non-secret identifier for this local
        // React Query cache session.
        nonce: crypto.randomUUID(),

        initialChat: data,
      });

      setAccessToken("");

    } catch (error) {
      setError(
        error.message ||
        "Unable to open customer conversation."
      );

    } finally {
      setLoading(false);
      opening.current = false;
    }
  }

  if (session) {
    return (
      <CustomerChat
        key={session.nonce}
        id={id}
        session={session}
        onClose={closeSession}
      />
    );
  }

  return (
    <main className="customer-access-page">
      <form
        className="customer-access-card"
        onSubmit={handleSubmit}
      >
        <div className="customer-access-icon">
          <PackageCheck size={30} />
        </div>

        <h1>Delivery assistance</h1>

        <p>
          Enter the temporary access token provided
          for your delivery conversation.
        </p>

        <label htmlFor="chat-access-token">
          Customer access token
        </label>

        <div className="customer-access-input">
          <KeyRound size={18} />

          <input
            id="chat-access-token"
            type="password"
            value={accessToken}
            onChange={(event) =>
              setAccessToken(
                event.target.value
              )
            }
            placeholder="Enter customer token"
            autoComplete="off"
            maxLength={256}
            required
            disabled={loading}
          />
        </div>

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
            ? "Verifying..."
            : "Open conversation"}

          <ArrowRight size={18} />
        </button>

        <p className="customer-access-note">
          Your access is restricted to this
          conversation.
        </p>
      </form>
    </main>
  );
}

export default function CustomerChatPage() {
  const { id } = useParams();

  return (
    <ChatSessionGate
      key={id}
      id={id}
    />
  );
}