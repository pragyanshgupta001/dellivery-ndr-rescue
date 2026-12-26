import {
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import { useAuth } from "../auth/AuthContext";
import { ApiError } from "../api/client";

export function useOpsMutation(mutationFn) {
  const { token, logout } = useAuth();

  const queryClient = useQueryClient();

  return useMutation({
    retry: false,

    gcTime: 0,

    mutationFn: (variables) => {
      if (!token) {
        throw new ApiError(
          401,
          "Operations session expired."
        );
      }

      return mutationFn(token, variables);
    },

    onSettled: async (_data, error) => {
      if (error?.status === 401) {
        logout();
        return;
      }

      // Refresh current operational data after a write,
      // including when its outcome is uncertain.
      await queryClient.invalidateQueries({
        queryKey: ["ops"],
      });
    },
  });
}