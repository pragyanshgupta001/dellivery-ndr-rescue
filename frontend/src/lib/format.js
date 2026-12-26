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
    SUCCEEDED: "Succeeded",
    UNKNOWN: "Outcome uncertain",
    PENDING: "Pending",
    FAILED: "Failed",
    CANCELLED: "Cancelled",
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

export function formatIdentifier(value) {
  if (!value) return "—";

  return value
    .toLowerCase()
    .split("_")
    .map((word) =>
      word.charAt(0).toUpperCase() +
      word.slice(1)
    )
    .join(" ");
}

export function formatAction(value) {
  const labels = {
    REATTEMPT: "Schedule re-attempt",
    UPDATE_ADDRESS: "Update delivery address",
    SWITCH_TO_PREPAID: "Switch to prepaid",
    CONFIRM_RTO: "Confirm return to origin",
    OPT_OUT: "Customer opt-out",
  };

  return labels[value] || formatIdentifier(value);
}

export function formatLanguage(value) {
  const labels = {
    en: "English",
    hi: "Hindi",
    hinglish: "Hinglish",
    ta: "Tamil",
  };

  return labels[value] || "Unknown";
}

export function formatEvent(value) {
  const labels = {
    NDR_IMPORTED: "NDR event imported",
    DELIVERY_FAILED: "Delivery attempt failed",

    CONVERSATION_STARTED: "Conversation started",

    CUSTOMER_MESSAGE_RECEIVED: "Customer replied",

    AGENT_MESSAGE_SENT: "AI message sent",

    REMINDER_SENT: "Reminder sent",

    NO_REPLY_ESCALATED: "Escalated to operations",

    HUMAN_TAKEOVER: "Human operator took control",

    HUMAN_MESSAGE_SENT: "Operator message sent",

    AI_CONTROL_RESUMED: "AI control resumed",

    ACTION_CONFIRMED: "Customer confirmed action",

    ACTION_REQUIRES_RECONCILIATION:
      "TMS outcome requires reconciliation",

    ACTION_RECOVERY_EXHAUSTED:
      "Automatic recovery attempts exhausted",

    CONVERSATION_RESOLVED: "Conversation resolved",
  };

  return labels[value] || formatIdentifier(value);
}