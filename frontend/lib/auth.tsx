"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

/**
 * Token strategy:
 *  - access token lives only in memory (this context). Never localStorage, so XSS can't
 *    lift a long-lived credential from storage.
 *  - refresh token is an httpOnly cookie JS can't see. On page load we call /refresh to
 *    get a fresh access token.
 *  - concurrent refreshes are collapsed into one request; the backend treats a second use
 *    of a rotated token as theft and kills the session.
 */

export type User = { id: string; email: string; created_at: string };

type AuthState = {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  api: <T>(path: string, body?: object) => Promise<T>;
};

const AuthContext = createContext<AuthState | null>(null);
const CSRF = { "X-Requested-With": "sentinelai" };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function errorFrom(res: Response): Promise<ApiError> {
  let msg = `Request failed (${res.status})`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") msg = body.detail;
    else if (Array.isArray(body.detail)) msg = body.detail.map((d: { msg: string }) => d.msg).join(", ");
  } catch {}
  return new ApiError(res.status, msg);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const tokenRef = useRef<string | null>(null);
  const refreshing = useRef<Promise<string | null> | null>(null);

  const refresh = useCallback((): Promise<string | null> => {
    if (!refreshing.current) {
      const run = async () => {
        try {
          const res = await fetch("/api/auth/refresh", { method: "POST", headers: CSRF, credentials: "same-origin" });
          if (!res.ok) {
            tokenRef.current = null;
            return null;
          }
          const { access_token } = await res.json();
          tokenRef.current = access_token;
          return access_token as string;
        } finally {
          refreshing.current = null;
        }
      };
      // One tab at a time: two tabs sending the same cookie at once would look like a stolen token.
      // navigator.locks is missing on plain http (except localhost).
      refreshing.current = (async () =>
        navigator.locks ? await navigator.locks.request("sentinel-refresh", run) : await run())();
    }
    return refreshing.current;
  }, []);

  const apiFetch = useCallback(
    async (path: string, init: RequestInit = {}) => {
      const send = (token: string | null) => {
        const headers = new Headers(init.headers);
        if (token) headers.set("Authorization", `Bearer ${token}`);
        return fetch(path, { ...init, headers, credentials: "same-origin" });
      };
      let res = await send(tokenRef.current);
      if (res.status === 401) {
        const fresh = await refresh();
        if (!fresh) {
          setUser(null);
          return res;
        }
        res = await send(fresh);
      }
      return res;
    },
    [refresh],
  );

  /** GET, or POST when there is a body. Throws an ApiError whose message can be shown to the user. */
  const api = useCallback(
    async <T,>(path: string, body?: object): Promise<T> => {
      const post = { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
      const res = await apiFetch(path, body && post);
      if (!res.ok) throw await errorFrom(res);
      return res.json();
    },
    [apiFetch],
  );

  const loadMe = useCallback(async () => {
    const res = await apiFetch("/api/auth/me");
    setUser(res.ok ? await res.json() : null);
  }, [apiFetch]);

  useEffect(() => {
    (async () => {
      if (await refresh()) await loadMe();
      setReady(true);
    })();
  }, [refresh, loadMe]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
        credentials: "same-origin",
      });
      if (!res.ok) throw await errorFrom(res);
      tokenRef.current = (await res.json()).access_token;
      await loadMe();
    },
    [loadMe],
  );

  const register = useCallback(
    async (email: string, password: string) => {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) throw await errorFrom(res);
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(async () => {
    await fetch("/api/auth/logout", { method: "POST", headers: CSRF, credentials: "same-origin" });
    tokenRef.current = null;
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, ready, login, register, logout, api }),
    [user, ready, login, register, logout, api],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
