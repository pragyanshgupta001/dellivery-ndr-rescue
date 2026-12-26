import {
  useEffect,
  useRef,
} from "react";

import {
  Bot,
  UserRound,
  Headset,
  ShieldCheck,
} from "lucide-react";

import { formatDate } from "../../lib/format";

import { EmptyState } from "../Feedback";

const senderConfig = {
  CUSTOMER: {
    label: "Customer",
    icon: UserRound,
    className: "message-customer",
  },

  AGENT: {
    label: "AI agent",
    icon: Bot,
    className: "message-agent",
  },

  HUMAN: {
    label: "Human operator",
    icon: Headset,
    className: "message-human",
  },
};

export default function ConversationMessages({
  messages = [],
}) {
  const scrollRef = useRef(null);
  const atBottom = useRef(true);

  function handleScroll() {
    const element = scrollRef.current;

    if (!element) return;

    atBottom.current =
      element.scrollHeight -
        element.scrollTop -
        element.clientHeight < 80;
  }

  useEffect(() => {
    const element = scrollRef.current;

    // Do not interrupt the operator if they are
    // reading older conversation messages.
    if (element && atBottom.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [messages.length]);

  return (
    <article className="panel conversation-panel">
      <div className="panel-heading">
        <h2>Conversation history</h2>

        <span className="muted privacy-label">
          <ShieldCheck size={16} />
          PII masked
        </span>
      </div>

      <div
        ref={scrollRef}
        className="conversation-scroll"
        onScroll={handleScroll}
      >
        {messages.length === 0 && (
          <EmptyState message="No conversation messages." />
        )}

        {messages.map((message) => {
          const config =
            senderConfig[message.sender] || {
              label: message.sender,
              icon: UserRound,
              className: "message-agent",
            };

          const Icon = config.icon;

          return (
            <div
              key={message.id}
              className={`message-row ${config.className}`}
            >
              <div className="message-avatar">
                <Icon size={17} />
              </div>

              <div className="message-content">
                <div className="message-meta">
                  <strong>{config.label}</strong>

                  <span>
                    {formatDate(message.created_at)}
                  </span>
                </div>

                <div
                  className="message-bubble"
                  dir="auto"
                >
                  {message.text}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </article>
  );
}