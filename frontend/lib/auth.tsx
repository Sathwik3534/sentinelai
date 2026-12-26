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
 *  - only a 401 means signed out. A server with a problem says nothing about the session.
 */

export type User = { id: string; email: string; created_at: string };

type AuthState = {
  user: User | null;
  ready: boolean; // do we know whether someone is signed in?
  unreachable: boolean; // the server can't tell us yet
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

/** Without a time limit, one lost answer would freeze a page that looks as if nothing was wrong. */
async function send(path: string, init: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(path, { ...init, credentials: "same-origin", signal: AbortSignal.timeout(10_000) });
  } catch {
    throw new ApiError(504, "The server doesn't answer");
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
  const [unreachable, setUnreachable] = useState(false);
  const tokenRef = useRef<string | null>(null);
  const refreshing = useRef<Promise<string | null> | null>(null);

  const refresh = useCallback((): Promise<string | null> => {
    if (!refreshing.current) {
      const run = async () => {
        try {
          const res = await send("/api/auth/refresh", { method: "POST", headers: CSRF });
          if (!res.ok && res.status !== 401) throw await errorFrom(res);
          return (tokenRef.current = res.ok ? ((await res.json()).access_token as string) : null);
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
      const sendWith = (token: string | null) => {
        const headers = new Headers(init.headers);
        if (token) headers.set("Authorization", `Bearer ${token}`);
        return send(path, { ...init, headers });
      };
      let res = await sendWith(tokenRef.current);
      if (res.status === 401) {
        const fresh = await refresh();
        if (!fresh) {
          setUser(null);
          return res;
        }
        res = await sendWith(fresh);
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
    if (!res.ok && res.status !== 401) throw await errorFrom(res);
    setUser(res.ok ? await res.json() : null);
  }, [apiFetch]);

  useEffect(() => {
    let again: ReturnType<typeof setTimeout>;
    let left = false;
    async function open() {
      try {
        if (await refresh()) await loadMe();
        setReady(true);
      } catch {
        setUnreachable(true);
        if (!left) again = setTimeout(open, 2000);
      }
    }
    open();
    return () => {
      left = true;
      clearTimeout(again);
    };
  }, [refresh, loadMe]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await send("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) throw await errorFrom(res);
      tokenRef.current = (await res.json()).access_token;
      await loadMe();
    },
    [loadMe],
  );

  const register = useCallback(
    async (email: string, password: string) => {
      const res = await send("/api/auth/register", {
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
    const res = await send("/api/auth/logout", { method: "POST", headers: CSRF });
    if (!res.ok) throw await errorFrom(res); // the session is still alive, so don't pretend that it isn't
    tokenRef.current = null;
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, ready, unreachable, login, register, logout, api }),
    [user, ready, unreachable, login, register, logout, api],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
