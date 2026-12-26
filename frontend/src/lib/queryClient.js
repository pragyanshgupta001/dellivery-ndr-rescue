import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,

      gcTime: 5 * 60 * 1000,

      refetchOnWindowFocus: true,

      retry: (failureCount, error) => {
        const temporaryFailure =
          error.status === 0 ||
          error.status >= 500;

        return (
          temporaryFailure &&
          failureCount < 1
        );
      },
    },

    mutations: {
      retry: false,
    },
  },
});