"use client";

import * as React from "react";

import { isApiError, onSessionEnded, onSessionRefreshed, setCsrfToken } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { SessionInfo, User } from "@/lib/api/schemas";

/**
 * Client-side view of the server session. The server is the authority: this state only
 * decides what to render. Tokens live in HttpOnly cookies; the CSRF token is kept in memory.
 */
export type SessionState =
  | { status: "loading" }
  | { status: "authenticated"; user: User }
  | { status: "anonymous"; reason: "signed_out" | "expired" | "initial" }
  | { status: "unavailable"; message: string };

interface SessionContextValue {
  state: SessionState;
  user: User | null;
  /** Re-read the session from the server (e.g. after a backend outage). */
  reload: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<User>;
  signUp: (input: { email: string; password: string; fullName: string }) => Promise<User>;
  signOut: () => Promise<void>;
  /** Mark the local session as ended (account deleted, logged out everywhere). */
  clear: (reason?: "signed_out" | "expired") => void;
  setUser: (user: User) => void;
}

const SessionContext = React.createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = React.useState<SessionState>({ status: "loading" });

  const accept = React.useCallback((session: SessionInfo) => {
    setCsrfToken(session.csrf_token);
    setState({ status: "authenticated", user: session.user });
    return session.user;
  }, []);

  const clear = React.useCallback((reason: "signed_out" | "expired" = "signed_out") => {
    setCsrfToken(null);
    setState({ status: "anonymous", reason });
  }, []);

  const reload = React.useCallback(async () => {
    try {
      // A 401 makes the client try one refresh first, so an expired access cookie with a
      // valid refresh cookie restores the session transparently.
      accept(await api.me());
    } catch (error) {
      if (isApiError(error) && error.status === 401) {
        setCsrfToken(null);
        setState({ status: "anonymous", reason: "initial" });
      } else {
        setState({
          status: "unavailable",
          message: isApiError(error) ? error.message : "The backend could not be reached.",
        });
      }
    }
  }, [accept]);

  React.useEffect(() => {
    // Initial session restore after a page load or refresh.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- async load, state set on completion
    void reload();
  }, [reload]);

  React.useEffect(() => {
    const offEnded = onSessionEnded(() =>
      setState((prev) =>
        prev.status === "authenticated" ? { status: "anonymous", reason: "expired" } : prev,
      ),
    );
    const offRefreshed = onSessionRefreshed((session) =>
      setState((prev) =>
        prev.status === "authenticated" && prev.user.id !== session.user.id
          ? { status: "authenticated", user: session.user }
          : prev,
      ),
    );
    return () => {
      offEnded();
      offRefreshed();
    };
  }, []);

  const value = React.useMemo<SessionContextValue>(
    () => ({
      state,
      user: state.status === "authenticated" ? state.user : null,
      reload,
      clear,
      signIn: async (email, password) => accept(await api.login({ email, password })),
      signUp: async ({ email, password, fullName }) =>
        accept(await api.register({ email, password, full_name: fullName })),
      signOut: async () => {
        try {
          await api.logout();
        } finally {
          clear("signed_out");
        }
      },
      setUser: (user) => setState({ status: "authenticated", user }),
    }),
    [state, reload, clear, accept],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const ctx = React.useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>.");
  return ctx;
}

/** The signed-in user; only valid inside the protected application shell. */
export function useCurrentUser(): User {
  const { user } = useSession();
  if (!user) throw new Error("useCurrentUser called without an authenticated session.");
  return user;
}

/** Only allow same-site relative paths as post-login destinations (no open redirects). */
export function safeNextPath(raw: string | null | undefined, fallback = "/dashboard"): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return fallback;
  }
  if (raw.startsWith("/login") || raw.startsWith("/register")) return fallback;
  return raw;
}
