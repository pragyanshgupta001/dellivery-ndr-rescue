import {
  useState,
  useCallback,
  useMemo,
} from "react";

import { useQueryClient } from "@tanstack/react-query";

import { AuthContext } from "./AuthContext";

import { opsApi } from "../api/ops";
import { ApiError } from "../api/client";

export default function AuthProvider({ children }) {
  const [token, setToken] = useState(null);

  const queryClient = useQueryClient();

  const login = useCallback(
    async (accessToken) => {
      const candidate = accessToken.trim();

      if (!candidate) {
        throw new ApiError(
          400,
          "Enter your operations access token."
        );
      }

      // Validate the token with the actual backend.
      const metrics = await opsApi.getMetrics(candidate);

      if (typeof metrics?.total_ndrs !== "number") {
        throw new ApiError(
          502,
          "Unexpected dashboard response."
        );
      }

      queryClient.clear();

      queryClient.setQueryData(
        ["ops", "metrics"],
        metrics
      );

      setToken(candidate);
    },
    [queryClient]
  );

  const logout = useCallback(() => {
    setToken(null);

    // Remove cached data from the previous session.
    queryClient.clear();
  }, [queryClient]);

  const value = useMemo(
    () => ({
      token,
      isAuthenticated: Boolean(token),
      login,
      logout,
    }),
    [token, login, logout]
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}