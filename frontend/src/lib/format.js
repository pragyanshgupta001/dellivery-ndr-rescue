export function formatNumber(value) {
  if (value === null || value === undefined) {
    return "—";
  }

  return new Intl.NumberFormat("en-IN").format(value);
}

export function formatMinutes(value) {
  if (value === null || value === undefined) {
    return "—";
  }

  return `${Number(value).toFixed(1)} min`;
}

export function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatStatus(value) {
  const labels = {
    UNCONTACTED: "Not contacted",
    ACTIVE: "Active",
    AWAITING_CONFIRMATION: "Awaiting confirmation",
    ACTION_PENDING: "TMS action pending",
    HANDOFF: "Human takeover",
    RESOLVED: "Resolved",
    OPTED_OUT: "Opted out",
    CLOSED: "Closed",
  };

  return labels[value] || value || "Unknown";
}

export function formatReason(value) {
  const labels = {
    CUSTOMER_NOT_REACHABLE: "Customer unreachable",
    ADDRESS_ISSUE: "Address issue",
    FUTURE_DELIVERY_REQUESTED: "Future delivery requested",
    CUSTOMER_REFUSED: "Customer refused",
    COD_NOT_READY: "COD not ready",
  };

  return labels[value] || value || "Unknown";
}