"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./api";
import { getSupabaseBrowserClient } from "./supabase";
import type { AuthUser, TokenResponse } from "./types";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  registerWorkspace: (input: {
    email: string;
    password: string;
    full_name: string;
    tenant_name: string;
    default_country: string;
    default_timezone: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshUser = useCallback(async () => {
    try {
      const me = await apiFetch<AuthUser>("/api/v1/auth/me");
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(
    async (email: string, password: string) => {
      const sb = getSupabaseBrowserClient();
      if (sb) {
        const { data, error } = await sb.auth.signInWithPassword({ email, password });
        if (error || !data.session?.access_token) {
          throw new Error(error?.message || "Supabase sign-in failed.");
        }
        await apiFetch("/api/v1/auth/session", {
          method: "POST",
          bearerToken: data.session.access_token,
          body: JSON.stringify({ refresh_token: data.session.refresh_token }),
        });
      } else {
        await apiFetch<TokenResponse>("/api/v1/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
      }
      queryClient.clear();
      await refreshUser();
    },
    [queryClient, refreshUser]
  );

  const registerWorkspace = useCallback(
    async (input: {
      email: string;
      password: string;
      full_name: string;
      tenant_name: string;
      default_country: string;
      default_timezone: string;
    }) => {
      const sb = getSupabaseBrowserClient();
      if (sb) {
        const { data, error } = await sb.auth.signUp({
          email: input.email,
          password: input.password,
          options: { data: { full_name: input.full_name } },
        });
        if (!error && data.session?.access_token) {
          await apiFetch("/api/v1/auth/bootstrap-workspace", {
            method: "POST",
            bearerToken: data.session.access_token,
            body: JSON.stringify({
              tenant_name: input.tenant_name,
              full_name: input.full_name,
              default_country: input.default_country,
              default_timezone: input.default_timezone,
              refresh_token: data.session.refresh_token,
            }),
          });
        } else {
          await apiFetch<TokenResponse>("/api/v1/auth/register", {
            method: "POST",
            body: JSON.stringify(input),
          });
        }
      } else {
        await apiFetch<TokenResponse>("/api/v1/auth/register", {
          method: "POST",
          body: JSON.stringify(input),
        });
      }
      queryClient.clear();
      await refreshUser();
    },
    [queryClient, refreshUser]
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // ignore network failure during local signout cleanup
    }
    const sb = getSupabaseBrowserClient();
    if (sb) {
      await sb.auth.signOut();
    }
    queryClient.clear();
    setUser(null);
  }, [queryClient]);

  return (
    <AuthContext.Provider value={{ user, loading, login, registerWorkspace, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
