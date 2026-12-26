import { apiRequest } from "./client";

export const opsApi = {
  getMetrics(token, signal) {
    return apiRequest("/api/ops/metrics", {
      token,
      signal,
    });
  },

  getNdrs(token, filters = {}, signal) {
    const params = new URLSearchParams();

    Object.entries(filters).forEach(([key, value]) => {
      if (
        value !== undefined &&
        value !== null &&
        value !== ""
      ) {
        params.set(key, String(value));
      }
    });

    const query = params.toString();

    return apiRequest(
      `/api/ops/ndrs${query ? `?${query}` : ""}`,
      { token, signal }
    );
  },

  getConversation(token, id, signal) {
    return apiRequest(
      `/api/ops/conversations/${id}`,
      { token, signal }
    );
  },

  getTimeline(token, shipmentId, signal) {
    return apiRequest(
      `/api/ops/shipments/${shipmentId}/timeline`,
      { token, signal }
    );
  },

  takeover(token, id) {
    return apiRequest(
      `/api/ops/conversations/${id}/takeover`,
      {
        method: "POST",
        token,
      }
    );
  },

  release(token, id) {
    return apiRequest(
      `/api/ops/conversations/${id}/release`,
      {
        method: "POST",
        token,
      }
    );
  },

  sendMessage(token, id, text) {
    return apiRequest(
      `/api/ops/conversations/${id}/messages`,
      {
        method: "POST",
        token,
        body: { text },
      }
    );
  },

  createCustomerSession(token, id) {
    return apiRequest(
      `/api/ops/conversations/${id}/customer-session`,
      {
        method: "POST",
        token,
      }
    );
  },
};