import axios from "axios";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

// Bound requests so REST-backed views can leave their loading state and show
// an error/retry action when the API is unreachable.
export const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 15000 });

let currentToken = null;
let authFailureHandler = null;

/** Called by AuthContext whenever the token changes. */
export function setAuthToken(token) {
  currentToken = token;
}

export function setAuthFailureHandler(handler) {
  authFailureHandler = handler;
}

apiClient.interceptors.request.use((config) => {
  if (currentToken) {
    config.headers.Authorization = `Bearer ${currentToken}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && authFailureHandler) {
      authFailureHandler(error);
    }

    // Surface a consistent, readable message for the UI layer.
    const detail =
      error?.response?.data?.detail ||
      error?.message ||
      "Unexpected error talking to the simulation engine.";
    const method = error?.config?.method;
    const timedOut = ["ECONNABORTED", "ETIMEDOUT"].includes(error?.code);
    const write = ["post", "put", "patch", "delete"].includes(method);
    const lostWriteResponse = write && !error?.response && error?.code !== "ERR_CANCELED";
    const message = lostWriteResponse
      ? "The application did not receive a response. The request may still be processing. Check saved status before retrying."
      : timedOut ? "The status request timed out. Try loading it again."
        : !error?.response && error?.code !== "ERR_CANCELED"
          ? "The backend could not be reached. Reconnect and try loading the page again."
          : typeof detail === "string" ? detail : detail?.message || detail?.code || JSON.stringify(detail);
    const failure = new Error(message);
    failure.code = detail?.code;
    failure.status = error?.response?.status;
    failure.detail = detail;
    return Promise.reject(failure);
  }
);
