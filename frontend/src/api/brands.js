import { apiRequest } from "./client";

const configPath = (brand) =>
  "/api/ops/brand-config?" + new URLSearchParams({ brand }).toString();

export const brandsApi = {
  list(token, signal) {
    return apiRequest("/api/ops/brands", { token, signal });
  },
  get(token, brand, signal) {
    return apiRequest(configPath(brand), { token, signal });
  },
  save(token, brand, body) {
    return apiRequest(configPath(brand), { method: "PUT", token, body });
  },
};
