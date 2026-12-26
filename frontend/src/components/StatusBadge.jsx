import { formatStatus } from "../lib/format";

const statusColors = {
  ACTIVE: "blue",

  AWAITING_CONFIRMATION: "amber",
  ACTION_PENDING: "amber",
  HANDOFF: "amber",

  RESOLVED: "green",

  OPTED_OUT: "red",

  UNCONTACTED: "neutral",
  CLOSED: "neutral",
};

export default function StatusBadge({ status }) {
  const color =
    statusColors[status] || "neutral";

  return (
    <span className={`status-badge status-${color}`}>
      <span
        className="status-dot"
        aria-hidden="true"
      />

      {formatStatus(status)}
    </span>
  );
}