import {
  History,
  CircleCheck,
  MessageCircle,
  AlertTriangle,
  Headset,
  Package,
} from "lucide-react";

import {
  formatDate,
  formatEvent,
  formatIdentifier,
} from "../../lib/format";

import { EmptyState } from "../Feedback";

function getEventStyle(eventType) {
  if (
    eventType.includes("FAILED") ||
    eventType.includes("EXHAUSTED") ||
    eventType.includes("RECONCILIATION")
  ) {
    return {
      icon: AlertTriangle,
      color: "amber",
    };
  }

  if (
    eventType === "CONVERSATION_RESOLVED" ||
    eventType.includes("SUCCEEDED")
  ) {
    return {
      icon: CircleCheck,
      color: "green",
    };
  }

  if (
    eventType.includes("HUMAN") ||
    eventType.includes("ESCALATED")
  ) {
    return {
      icon: Headset,
      color: "amber",
    };
  }

  if (
    eventType.includes("MESSAGE") ||
    eventType.includes("CONVERSATION") ||
    eventType.includes("REMINDER")
  ) {
    return {
      icon: MessageCircle,
      color: "blue",
    };
  }

  return {
    icon: Package,
    color: "neutral",
  };
}

export default function ShipmentTimeline({
  events = [],
}) {
  return (
    <article className="panel timeline-panel">
      <div className="panel-heading">
        <h2>Shipment timeline</h2>
        <History size={20} />
      </div>

      {events.length === 0 ? (
        <EmptyState message="No timeline events recorded." />
      ) : (
        <ol className="timeline-list">
          {events.map((event, index) => {
            const { icon: Icon, color } =
              getEventStyle(event.event_type);

            return (
              <li
                className="timeline-item"
                key={
                  `${event.event_type}-` +
                  `${event.created_at}-${index}`
                }
              >
                <div
                  className={`timeline-icon icon-${color}`}
                >
                  <Icon size={17} />
                </div>

                <div>
                  <strong>
                    {formatEvent(event.event_type)}
                  </strong>

                  <div className="timeline-actor">
                    {formatIdentifier(event.actor)}
                  </div>

                  <div className="timeline-time">
                    {formatDate(event.created_at)}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </article>
  );
}