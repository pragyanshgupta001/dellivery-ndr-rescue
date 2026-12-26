import {
  useRef,
  useState,
} from "react";

import { Link } from "react-router-dom";

import {
  Headset,
  Bot,
  Send,
  KeyRound,
  Copy,
  Eye,
  EyeOff,
  ExternalLink,
} from "lucide-react";

import { opsApi } from "../../api/ops";

import { useAuth } from "../../auth/AuthContext";

import {
  useOpsMutation,
} from "../../hooks/useOpsMutation";

import {
  formatDate,
} from "../../lib/format";

export default function OperatorControls({
  conversation,
  disabled = false,
}) {
  const { token, logout } = useAuth();

  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const [pendingKind, setPendingKind] =
    useState(null);

  const [session, setSession] = useState(null);

  const [showToken, setShowToken] = useState(false);

  const [copyStatus, setCopyStatus] = useState("");

  const operationLock = useRef(false);

  const id = conversation.conversation_id;

  const eligible =
    !conversation.opted_out &&
    [
      "ACTIVE",
      "AWAITING_CONFIRMATION",
      "HANDOFF",
    ].includes(conversation.status);

  const canTakeover =
    eligible &&
    !conversation.human_takeover;

  const canRelease =
    eligible &&
    conversation.human_takeover &&
    conversation.status === "HANDOFF";

  const canSend = canRelease;

  const isBusy = Boolean(pendingKind);

  const mutation = useOpsMutation(
    (opsToken, variables) => {
      switch (variables.kind) {
        case "takeover":
          return opsApi.takeover(
            opsToken,
            id
          );

        case "release":
          return opsApi.release(
            opsToken,
            id
          );

        case "message":
          return opsApi.sendMessage(
            opsToken,
            id,
            variables.text
          );

        default:
          throw new Error(
            "Unsupported operations action."
          );
      }
    }
  );

  async function runAction(kind, text) {
    if (
      operationLock.current ||
      disabled
    ) {
      return;
    }

    operationLock.current = true;

    setPendingKind(kind);
    setError("");

    try {
      await mutation.mutateAsync({
        kind,
        text,
      });

      if (kind === "message") {
        setMessage("");
      }
    } catch (error) {
      if (error.status !== 401) {
        setError(
          error.status === 0 && kind === "message"
            ? "Message outcome is uncertain. Check conversation history before sending again."
            : error.message || "Operation failed."
        );
      }
    } finally {
      mutation.reset();

      setPendingKind(null);

      operationLock.current = false;
    }
  }

  function handleTakeover() {
    if (!canTakeover) return;

    const confirmed = window.confirm(
      "Take control of this conversation? " +
      "The AI will pause and unconfirmed delivery proposals will be cleared."
    );

    if (confirmed) {
      runAction("takeover");
    }
  }

  function handleRelease() {
    if (!canRelease) return;

    const confirmed = window.confirm(
      "Return control to the AI agent? " +
      "The agent will continue when the customer sends their next message."
    );

    if (confirmed) {
      runAction("release");
    }
  }

  function handleSend(event) {
    event.preventDefault();

    const text = message.trim();

    if (
      !canSend ||
      !text ||
      isBusy ||
      text.length > 2000
    ) {
      return;
    }

    runAction("message", text);
  }

  async function createSession() {
    if (
      operationLock.current ||
      disabled
    ) {
      return;
    }

    operationLock.current = true;

    setPendingKind("session");
    setError("");
    setSession(null);
    setShowToken(false);
    setCopyStatus("");

    try {
      const result =
        await opsApi.createCustomerSession(
          token,
          id
        );

      setSession({
        token: result.token,

        expiresAt:
          Date.now() +
          result.expires_in * 1000,
      });

    } catch (error) {
      if (error.status === 401) {
        logout();
      } else {
        setError(error.message);
      }
    } finally {
      setPendingKind(null);

      operationLock.current = false;
    }
  }

  async function copyToken() {
    try {
      await navigator.clipboard.writeText(
        session.token
      );

      setCopyStatus("Token copied.");
    } catch {
      setShowToken(true);

      setCopyStatus(
        "Clipboard unavailable. Copy the token manually."
      );
    }
  }

  return (
    <article className="panel">
      <div className="panel-heading">
        <h2>Operator controls</h2>
        <Headset size={20} />
      </div>

      <div className="control-mode">
        {conversation.human_takeover ? (
          <>
            <Headset size={20} />

            <div>
              <strong>Human-controlled</strong>
              <p>Automatic AI replies are paused.</p>
            </div>
          </>
        ) : (
          <>
            <Bot size={20} />

            <div>
              <strong>AI-controlled</strong>
              <p>
                The AI handles incoming customer
                messages when the case is active.
              </p>
            </div>
          </>
        )}
      </div>

      {conversation.opted_out && (
        <div className="warning-banner">
          The customer has opted out. Additional
          outbound messages are not permitted.
        </div>
      )}

      {conversation.status === "ACTION_PENDING" && (
        <div className="warning-banner">
          A confirmed TMS action is pending.
          Reconciliation is required before changing
          conversation control.
        </div>
      )}

      {error && (
        <div className="error-banner" role="alert">
          {error}
        </div>
      )}

      <div className="control-buttons">
        {canTakeover && (
          <button
            className="btn btn-primary"
            disabled={isBusy || disabled}
            onClick={handleTakeover}
          >
            <Headset size={17} />

            {pendingKind === "takeover"
              ? "Taking control..."
              : "Take over"}
          </button>
        )}

        {canRelease && (
          <button
            className="btn btn-secondary"
            disabled={isBusy || disabled}
            onClick={handleRelease}
          >
            <Bot size={17} />

            {pendingKind === "release"
              ? "Releasing..."
              : "Return to AI"}
          </button>
        )}
      </div>

      {canSend && (
        <form
          className="operator-message-form"
          onSubmit={handleSend}
        >
          <label htmlFor="operator-message">
            Message to customer
          </label>

          <textarea
            id="operator-message"
            value={message}
            onChange={(event) =>
              setMessage(event.target.value)
            }
            placeholder="Write a customer message..."
            maxLength={2000}
            rows={3}
            disabled={isBusy || disabled}
          />

          <div className="message-form-footer">
            <span className="muted">
              {message.length}/2000
            </span>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={
                !message.trim() ||
                isBusy ||
                disabled
              }
            >
              <Send size={16} />

              {pendingKind === "message"
                ? "Sending..."
                : "Send message"}
            </button>
          </div>
        </form>
      )}

      <section className="customer-session-section">
        <h3>Customer chat access</h3>

        <p className="muted">
          Generate a temporary token for this specific
          customer conversation.
        </p>

        <button
          className="btn btn-secondary"
          disabled={isBusy || disabled}
          onClick={createSession}
        >
          <KeyRound size={17} />

          {pendingKind === "session"
            ? "Generating..."
            : "Generate customer session"}
        </button>

        {session && (
          <div className="session-token-panel">
            <label htmlFor="customer-token">
              Temporary customer token
            </label>

            <div className="token-input-row">
              <input
                id="customer-token"
                type={
                  showToken
                    ? "text"
                    : "password"
                }
                readOnly
                autoComplete="off"
                value={session.token}
              />

              <button
                type="button"
                className="icon-button"
                aria-label={
                  showToken
                    ? "Hide token"
                    : "Reveal token"
                }
                onClick={() =>
                  setShowToken((previous) => !previous)
                }
              >
                {showToken
                  ? <EyeOff size={18} />
                  : <Eye size={18} />}
              </button>

              <button
                type="button"
                className="icon-button"
                aria-label="Copy customer token"
                onClick={copyToken}
              >
                <Copy size={18} />
              </button>
            </div>

            <p className="muted">
              Expires: {formatDate(session.expiresAt)}
            </p>

            {copyStatus && (
              <p role="status">
                {copyStatus}
              </p>
            )}

            <div className="customer-session-actions">
                <Link
                    to={`/chat/${id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-primary"
                >
                    <ExternalLink size={17} />
                    Open customer chat
                </Link>

                <button
                    className="btn btn-secondary"
                    onClick={() => {
                    setSession(null);
                    setCopyStatus("");
                    }}
                >
                    Hide session
                </button>
            </div>
          </div>
        )}
      </section>
    </article>
  );
}