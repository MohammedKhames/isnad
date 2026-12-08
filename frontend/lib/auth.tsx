"use client";
// Keeps the logged-in user for the whole app: token + who they are (tenant, role).
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { getMe, login as apiLogin, type Me } from "./api";

const KEY = "isnad_token";

type AuthState = {
  token: string | null;
  user: Me | null;
  ready: boolean;                 // false until we checked localStorage (avoids a flash of the login page)
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);

  const logout = useCallback(() => {
    localStorage.removeItem(KEY);
    setToken(null);
    setUser(null);
  }, []);

  // on page load: reuse a saved token, but only if the API still accepts it (it may have expired)
  useEffect(() => {
    const saved = localStorage.getItem(KEY);
    (saved ? getMe(saved) : Promise.reject(new Error("no saved token")))
      .then((me) => {
        setToken(saved);
        setUser(me);
      })
      .catch(() => localStorage.removeItem(KEY))
      .finally(() => setReady(true));
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const t = await apiLogin(username, password);
    const me = await getMe(t);
    localStorage.setItem(KEY, t);
    setToken(t);
    setUser(me);
  }, []);

  return <AuthContext.Provider value={{ token, user, ready, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
