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
 *  - all tabs share the cookie. If someone else has signed in since, this tab starts afresh as that user.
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

/**
 * Without a time limit, one lost answer would freeze a page that looks as if nothing was wrong. To save something, the
 * server waits up to 30 seconds for its turn. Giving up before that would call something failed that still happens.
 */
async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const signal = AbortSignal.timeout(init.method ? 40_000 : 10_000);
  try {
    return await fetch(path, { ...init, credentials: "same-origin", signal });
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

/** The user that an access token belongs to. Only the server can tell whether it's a real one. */
const ownerOf = (token: string): string =>
  JSON.parse(atob(token.split(".")[1].replaceAll("-", "+").replaceAll("_", "/"))).sub;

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
          // keepalive: the server swaps the cookie at once, so the answer has to arrive even if the page is left.
          // Otherwise the next page would send the old cookie, and that looks like a stolen one.
          const res = await send("/api/auth/refresh", { method: "POST", headers: CSRF, keepalive: true });
          if (!res.ok && res.status !== 401) throw await errorFrom(res);
          const before = tokenRef.current;
          const token: string | null = res.ok ? (await res.json()).access_token : null;
          if (before && token && ownerOf(before) !== ownerOf(token)) {
            location.reload();
            await new Promise(() => {}); // nothing that was clicked here may still be sent, now as somebody else
          }
          return (tokenRef.current = token);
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
