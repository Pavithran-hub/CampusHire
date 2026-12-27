import axios from "axios";

// Access token lives ONLY in JS memory (never localStorage) to protect against XSS.
let accessToken = null;
let lastRefreshAt = 0;
let inFlightRefresh = null;
let onAuthUpdate = null;
let onAuthFailure = null;

const REFRESH_LOCK_NAME = "campushire-auth-refresh";
const RECENT_REFRESH_MS = 10_000;

// BroadcastChannel synchronizes refreshed tokens & logouts across open tabs.
const authChannel =
  typeof BroadcastChannel !== "undefined"
    ? new BroadcastChannel("campushire-auth")
    : null;

if (authChannel) {
  authChannel.onmessage = (event) => {
    const msg = event?.data;
    if (!msg) return;
    if (msg.type === "TOKEN_REFRESHED" && msg.accessToken) {
      accessToken = msg.accessToken;
      lastRefreshAt = msg.refreshedAt || Date.now();
      if (onAuthUpdate) onAuthUpdate(msg.user);
    } else if (msg.type === "LOGOUT") {
      accessToken = null;
      lastRefreshAt = 0;
      if (onAuthFailure) onAuthFailure();
    }
  };
}

export function setAccessToken(token) {
  accessToken = token;
  if (token) {
    lastRefreshAt = Date.now();
  } else {
    lastRefreshAt = 0;
  }
}

export function getAccessToken() {
  return accessToken;
}

export function setAuthHandlers({ onUpdate, onFailure }) {
  onAuthUpdate = onUpdate || null;
  onAuthFailure = onFailure || null;
}

export function broadcastLogout() {
  if (authChannel) {
    authChannel.postMessage({ type: "LOGOUT" });
  }
}

export const api = axios.create({
  baseURL: "/api/v1",
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

async function executeRefreshLocked({ force = false } = {}) {
  // If another tab just refreshed while we waited for the lock, reuse its token.
  if (!force && accessToken && Date.now() - lastRefreshAt < RECENT_REFRESH_MS) {
    return { access_token: accessToken, reused_from_tab: true };
  }

  const { data } = await api.post("/auth/refresh");
  const now = Date.now();
  accessToken = data.access_token;
  lastRefreshAt = now;
  if (onAuthUpdate) onAuthUpdate(data.user);
  if (authChannel) {
    authChannel.postMessage({
      type: "TOKEN_REFRESHED",
      accessToken: data.access_token,
      user: data.user,
      refreshedAt: now,
    });
  }
  return data;
}

/**
 * Refresh the access token with single-flight deduplication within the tab
 * AND cross-tab serialization using the Web Locks API.
 */
export function refreshAccessToken({ force = false } = {}) {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }

  const run = async () => {
    if (typeof navigator !== "undefined" && navigator.locks?.request) {
      return navigator.locks.request(REFRESH_LOCK_NAME, () =>
        executeRefreshLocked({ force })
      );
    }
    return executeRefreshLocked({ force });
  };

  inFlightRefresh = run().finally(() => {
    inFlightRefresh = null;
  });
  return inFlightRefresh;
}

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const status = error?.response?.status;
    const url = original?.url || "";

    const isAuthCall =
      url.includes("/auth/login") ||
      url.includes("/auth/register") ||
      url.includes("/auth/refresh") ||
      url.includes("/auth/logout");

    if (status === 401 && !original?._retry && !isAuthCall) {
      original._retry = true;
      try {
        const data = await refreshAccessToken({ force: false });
        original.headers = original.headers || {};
        original.headers.Authorization = `Bearer ${data.access_token}`;
        return api(original);
      } catch (refreshError) {
        setAccessToken(null);
        if (onAuthFailure) onAuthFailure();
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

export function getErrorMessage(error) {
  return (
    error?.response?.data?.error?.message ||
    error?.message ||
    "Something went wrong. Please try again."
  );
}
