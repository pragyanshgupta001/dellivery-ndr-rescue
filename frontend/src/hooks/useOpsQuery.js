import { useEffect } from "react";

import { useQuery } from "@tanstack/react-query";

import { useAuth } from "../auth/AuthContext";

export function useOpsQuery(
  queryKey,
  queryFn,
  options = {}
) {
  const { token, logout } = useAuth();

  const query = useQuery({
    refetchInterval: 15_000,

    ...options,

    queryKey,

    queryFn: ({ signal }) => queryFn(token, signal),

    enabled:
      Boolean(token) &&
      (options.enabled ?? true),
  });

  const status = query.error?.status;

  useEffect(() => {
    if (status === 401) {
      logout();
    }
  }, [status, logout]);

  return query;
}