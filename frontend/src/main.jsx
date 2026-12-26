import React from "react";

import ReactDOM from "react-dom/client";

import { BrowserRouter } from "react-router-dom";

import {
  QueryClientProvider,
} from "@tanstack/react-query";

import { queryClient } from "./lib/queryClient";

import AuthProvider from "./auth/AuthProvider";

import App from "./App";

import "./index.css";
import "./styles/ops.css";
import "./styles/chat.css";

ReactDOM.createRoot(
  document.getElementById("root")
).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
);