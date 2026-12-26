import { apiRequest } from "./client";

export const chatApi = {
  getChat(token, id, signal) {
    return apiRequest(
      `/api/chat/${id}`,
      {
        token,
        signal,
      }
    );
  },

  sendMessage(token, id, text) {
    return apiRequest(
      `/api/chat/${id}/messages`,
      {
        method: "POST",
        token,
        body: { text },
      }
    );
  },
};