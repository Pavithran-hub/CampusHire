import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  api,
  broadcastLogout,
  refreshAccessToken,
  setAccessToken,
  setAuthHandlers,
} from "../services/api.js";

const AuthContext = createContext(null);

export function roleHomePath(role) {
  if (role === "admin") return "/admin";
  if (role === "recruiter") return "/recruiter";
  return "/student";
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setAuthHandlers({
      onUpdate: (nextUser) => {
        if (nextUser) setUser(nextUser);
      },
      onFailure: clearSession,
    });
    return () => setAuthHandlers({ onUpdate: null, onFailure: null });
  }, [clearSession]);

  // Silent refresh on initial page load (serialized via Web Locks across tabs).
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await refreshAccessToken({ force: false });
        if (!active) return;
        if (data?.user) {
          setUser(data.user);
        }
      } catch {
        if (!active) return;
        clearSession();
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [clearSession]);

  const login = useCallback(async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  const register = useCallback(async (name, email, password) => {
    const { data } = await api.post("/auth/register", { name, email, password });
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clearSession();
      broadcastLogout();
    }
  }, [clearSession]);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
