"use client";

// Login state. The token lives in localStorage so it survives a reload; React reads it
// with useSyncExternalStore so every component sees the same value, including other tabs.
//
// Trade-off: a token in localStorage can be read by any script on the page, so the site
// loads no third-party scripts. An httpOnly cookie would be safer but needs the API and
// the site on the same domain; see docs/frontend.md.

import { createContext, useCallback, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { ApiError, api, type User } from "./api";

const KEY = "safeshift.token";
const listeners = new Set<() => void>();

function readToken(): string | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const { token, expires } = JSON.parse(raw) as { token: string; expires: number };
    return Date.now() < expires ? token : null;
  } catch {
    return null;
  }
}

export function storeToken(token: string | null, expiresInSeconds = 0): void {
  if (token) {
    localStorage.setItem(KEY, JSON.stringify({ token, expires: Date.now() + expiresInSeconds * 1000 }));
  } else {
    localStorage.removeItem(KEY);
  }
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  const onStorage = (e: StorageEvent) => e.key === KEY && listener();
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

type AuthState = {
  token: string | null;
  user: User | null;
  /** False until the saved token has been checked with the server. */
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const token = useSyncExternalStore(subscribe, readToken, () => null);
  const [checked, setChecked] = useState<{ token: string; user: User | null } | null>(null);

  useEffect(() => {
    if (!token) return;
    let live = true;
    api
      .me(token)
      .then((user) => live && setChecked({ token, user }))
      .catch((err) => {
        if (!live) return;
        if (err instanceof ApiError && err.status === 401) storeToken(null);
        setChecked({ token, user: null });
      });
    return () => {
      live = false;
    };
  }, [token]);

  const login = useCallback(async (email: string, password: string) => {
    const t = await api.login(email, password);
    storeToken(t.access_token, t.expires_in);
  }, []);

  const register = useCallback(
    async (email: string, password: string) => {
      await api.register(email, password);
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(() => storeToken(null), []);

  const current = token && checked?.token === token ? checked : null;
  const value: AuthState = {
    token,
    user: current?.user ?? null,
    ready: !token || current !== null,
    login,
    register,
    logout,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
