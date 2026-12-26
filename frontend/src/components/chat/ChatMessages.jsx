import {
  useEffect,
  useRef,
} from "react";

import {
  Bot,
  Headset,
  UserRound,
} from "lucide-react";

import { formatDate } from "../../lib/format";

export default function ChatMessages({
  messages,
  copy,
}) {
  const containerRef = useRef(null);

  const atBottom = useRef(true);

  function handleScroll() {
    const element = containerRef.current;

    if (!element) return;

    atBottom.current =
      element.scrollHeight -
        element.scrollTop -
        element.clientHeight < 80;
  }

  useEffect(() => {
    const element = containerRef.current;

    if (
      element &&
      atBottom.current
    ) {
      element.scrollTop =
        element.scrollHeight;
    }
  }, [messages.length]);

  return (
    <div
      ref={containerRef}
      className="customer-chat-messages"
      onScroll={handleScroll}
      role="log"
      aria-live="polite"
      aria-relevant="additions"
    >
      {messages.length === 0 && (
        <p className="chat-empty">
          No messages yet.
        </p>
      )}

      {messages.map((message) => {
        const isCustomer =
          message.sender === "CUSTOMER";

        const isHuman =
          message.sender === "HUMAN";

        const Icon = isCustomer
          ? UserRound
          : isHuman
            ? Headset
            : Bot;

        const senderLabel = isCustomer
          ? copy.customer
          : isHuman
            ? copy.operator
            : copy.agent;

        return (
          <div
            key={message.id}
            className={
              `customer-chat-row ${
                isCustomer
                  ? "chat-outgoing"
                  : "chat-incoming"
              }`
            }
          >
            {!isCustomer && (
              <div className="chat-avatar">
                <Icon size={17} />
              </div>
            )}

            <div className="customer-chat-bubble">
              <span className="chat-sender">
                {senderLabel}
              </span>

              <div
                className="chat-message-text"
                dir="auto"
              >
                {message.text}
              </div>

              <div className="chat-timestamp">
                {formatDate(message.created_at)}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}