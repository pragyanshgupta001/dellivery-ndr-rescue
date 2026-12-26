import {
  useEffect,
  useRef,
  useState,
} from "react";

import { useQuery } from "@tanstack/react-query";

import {
  PackageCheck,
  RefreshCw,
  LogOut,
  Send,
  LoaderCircle,
  BellOff,
  AlertTriangle,
} from "lucide-react";

import { chatApi } from "../../api/chat";

import { getChatCopy } from "../../lib/chatCopy";

import ChatMessages from "./ChatMessages";

const ACTIVE_STATUSES = [
  "ACTIVE",
  "AWAITING_CONFIRMATION",
  "HANDOFF",
];

const ACCESS_ERRORS = [
  401,
  403,
  404,
];

export default function CustomerChat({
  id,
  session,
  onClose,
}) {
  const [draft, setDraft] = useState("");

  const [sending, setSending] =
    useState(false);

  const [problem, setProblem] =
    useState("");

  const [uncertain, setUncertain] =
    useState(false);

  const sendingLock = useRef(false);

  const query = useQuery({
    queryKey: [
      "customer-chat",
      id,
      session.nonce,
    ],

    queryFn: ({ signal }) =>
      chatApi.getChat(
        session.token,
        id,
        signal
      ),

    initialData: session.initialChat,

    staleTime: 0,

    // Do not retain sensitive customer history
    // after the chat session is no longer in use.
    gcTime: 0,

    refetchInterval: 3000,

    refetchIntervalInBackground: false,

    refetchOnWindowFocus: true,

    retry: (failureCount, error) =>
      failureCount < 1 &&
      (
        error.status === 0 ||
        error.status >= 500
      ),
  });

  const chat = query.data;

  const copy = getChatCopy(
    chat.language
  );

  const accessError = ACCESS_ERRORS.includes(
    query.error?.status
  );

  useEffect(() => {
    if (accessError) {
      onClose(
        "Your customer session has expired or is no longer available."
      );
    }
  }, [accessError, onClose]);

  const optedOut =
    chat.opted_out ||
    chat.status === "OPTED_OUT";

  const isClosed = [
    "CLOSED",
    "RESOLVED",
  ].includes(chat.status);

  const isPending =
    chat.status === "ACTION_PENDING";

  const canCompose =
    !optedOut &&
    ACTIVE_STATUSES.includes(chat.status) &&
    !query.isError &&
    !uncertain &&
    !sending;

  let statusText = chat.human_takeover
    ? copy.human
    : copy.ai;

  if (optedOut) {
    statusText = copy.optedOut;

  } else if (isClosed) {
    statusText = copy.closed;

  } else if (isPending) {
    statusText = copy.pending;
  }

  async function sendText(
    value,
    isStop = false
  ) {
    const text = value.trim();

    if (
      !text ||
      text.length > 2000 ||
      sendingLock.current ||
      optedOut ||
      accessError
    ) {
      return;
    }

    if (
      !isStop &&
      !canCompose
    ) {
      return;
    }

    sendingLock.current = true;

    setSending(true);
    setProblem("");

    try {
      await chatApi.sendMessage(
        session.token,
        id,
        text
      );

      setDraft("");

      // The POST response does not contain
      // persistent message IDs.
      // Retrieve authoritative conversation history.
      const result = await query.refetch();

      if (result.isError) {
        setProblem(
          "Message submitted. Unable to refresh the conversation yet."
        );
      }

    } catch (error) {
      if (
        ACCESS_ERRORS.includes(
          error.status
        )
      ) {
        onClose(
          "Your customer session is no longer available."
        );

        return;
      }

      if (
        error.status === 0 ||
        error.status >= 500
      ) {
        setUncertain(true);

        setProblem(
          "We could not confirm whether your message was processed. Check the conversation history before sending again."
        );

      } else {
        setProblem(
          error.message ||
          "Unable to send message."
        );
      }

      // A failed HTTP response does not always
      // mean that the message failed to reach
      // the backend.
      await query.refetch();

    } finally {
      sendingLock.current = false;
      setSending(false);
    }
  }

  function handleSubmit(event) {
    event.preventDefault();

    sendText(draft);
  }

  function handleKeyDown(event) {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();

      event.currentTarget.form?.requestSubmit();
    }
  }

  function handleStop() {
    if (
      optedOut ||
      sending
    ) {
      return;
    }

    const confirmed = window.confirm(
      copy.stopConfirm
    );

    if (confirmed) {
      sendText("STOP", true);
    }
  }

  async function reviewHistory() {
    const result = await query.refetch();

    if (!result.isError) {
      setUncertain(false);
      setProblem("");
    }
  }

  // Never continue displaying private history
  // after the backend rejects access.
  if (accessError) {
    return (
      <main className="customer-access-page">
        <p role="status">
          Customer session expired.
        </p>
      </main>
    );
  }

  return (
    <main className="customer-chat-page">
      <section className="customer-chat-shell">

        <header className="customer-chat-header">
          <div className="customer-brand-icon">
            <PackageCheck size={26} />
          </div>

          <div className="customer-header-info">
            <h1>{copy.title}</h1>

            <p>{chat.brand}</p>

            <span>{statusText}</span>
          </div>

          <div className="customer-header-actions">
            <button
              type="button"
              className="chat-header-button"
              aria-label="Refresh conversation"
              title="Refresh conversation"
              disabled={query.isFetching}
              onClick={() => query.refetch()}
            >
              <RefreshCw
                size={19}
                className={
                  query.isFetching
                    ? "spin"
                    : ""
                }
              />
            </button>

            <button
              type="button"
              className="chat-header-button"
              aria-label="Leave customer session"
              title="Leave session"
              disabled={sending}
              onClick={() => onClose()}
            >
              <LogOut size={19} />
            </button>
          </div>
        </header>

        <ChatMessages
          messages={chat.messages}
          copy={copy}
        />

        {sending && (
          <div
            className="chat-processing"
            role="status"
          >
            <LoaderCircle
              size={16}
              className="spin"
            />

            {copy.sending}
          </div>
        )}

        {query.isError && (
          <div
            className="chat-warning"
            role="alert"
          >
            <AlertTriangle size={17} />

            Unable to refresh conversation.
            Showing the last loaded messages.
          </div>
        )}

        {problem && (
          <div
            className="chat-warning"
            role="alert"
          >
            {problem}

            {uncertain && (
              <button
                type="button"
                className="btn btn-secondary"
                disabled={
                  sending ||
                  query.isFetching
                }
                onClick={reviewHistory}
              >
                I've checked the history — continue
              </button>
            )}
          </div>
        )}

        <div className="customer-chat-footer">
          {optedOut ? (
            <div className="chat-terminal">
              {copy.optedOut}
            </div>

          ) : isClosed ? (
            <div className="chat-terminal">
              {copy.closed}
            </div>

          ) : isPending ? (
            <div className="chat-terminal">
              {copy.pending}
            </div>

          ) : (
            <form
              className="customer-composer"
              onSubmit={handleSubmit}
            >
              <textarea
                value={draft}
                onChange={(event) =>
                  setDraft(event.target.value)
                }
                onKeyDown={handleKeyDown}
                placeholder={copy.placeholder}
                aria-label={copy.placeholder}
                rows={2}
                maxLength={2000}
                disabled={!canCompose}
              />

              <button
                type="submit"
                className="customer-send-button"
                aria-label={copy.send}
                title={copy.send}
                disabled={
                  !canCompose ||
                  !draft.trim()
                }
              >
                {sending
                  ? (
                    <LoaderCircle
                      size={21}
                      className="spin"
                    />
                  )
                  : <Send size={21} />}
              </button>
            </form>
          )}

          {!optedOut && (
            <button
              type="button"
              className="customer-optout-button"
              disabled={sending}
              onClick={handleStop}
            >
              <BellOff size={14} />

              {copy.stop}
            </button>
          )}
        </div>
      </section>
    </main>
  );
}