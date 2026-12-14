"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, InlineAlert, Input, Select } from "@/components/ui/primitives";

function AuthPageContent() {
  const { user, loading, login, registerWorkspace } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next") || "/";

  const [mode, setMode] = useState<"login" | "setup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [tenantName, setTenantName] = useState("");
  const [country, setCountry] = useState("IN");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/auth")) {
      const targetNext = `${window.location.pathname}${window.location.search}`;
      router.replace(`/auth?next=${encodeURIComponent(targetNext)}`);
      return;
    }
    if (!loading && user) {
      window.location.assign(nextPath.startsWith("/") ? nextPath : "/");
    }
  }, [loading, user, router, nextPath]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await registerWorkspace({
          email,
          password,
          full_name: fullName,
          tenant_name: tenantName,
          default_country: country,
          default_timezone: timezone,
        });
      }
      window.location.assign(nextPath.startsWith("/") ? nextPath : "/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-blue-700">AI Sales Department</p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">Company Workspace Access</h1>
          <p className="mt-1 text-sm text-slate-500">
            Shared multi-tenant sales workspace protected by RBAC and PostgreSQL RLS.
          </p>
        </div>

        <Card>
          <CardHeader>
            <div className="flex gap-2 border-b border-slate-100 pb-3">
              <Button
                type="button"
                variant={mode === "login" ? "primary" : "outline"}
                size="sm"
                className="flex-1"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
              >
                Sign In to Workspace
              </Button>
              <Button
                type="button"
                variant={mode === "setup" ? "primary" : "outline"}
                size="sm"
                className="flex-1"
                onClick={() => {
                  setMode("setup");
                  setError(null);
                }}
              >
                New Company Setup
              </Button>
            </div>
            <CardTitle className="pt-2">
              {mode === "login" ? "Sign in with company credentials" : "Initialize Company Workspace (Owner)"}
            </CardTitle>
            <CardDescription>
              {mode === "login"
                ? "Team members (Owner, Manager, Human SDR, Viewer) sign in with credentials provisioned by the workspace owner."
                : "Creates an isolated company tenant with safe draft-and-approve defaults."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              {error && <InlineAlert tone="error" message={error} />}

              {mode === "setup" && (
                <>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Company / Workspace Name</label>
                    <Input
                      required
                      minLength={2}
                      value={tenantName}
                      onChange={(e) => setTenantName(e.target.value)}
                      placeholder="Acme Technologies Pvt Ltd"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Owner Full Name</label>
                    <Input
                      required
                      minLength={2}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Sameer Shaik"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Work Email</label>
                <Input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="owner@company.com"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Password</label>
                <Input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                />
              </div>

              {mode === "setup" && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Default Country</label>
                    <Select value={country} onChange={(e) => setCountry(e.target.value)}>
                      <option value="IN">India (IN)</option>
                      <option value="US">United States (US)</option>
                      <option value="UK">United Kingdom (UK)</option>
                      <option value="UAE">UAE</option>
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Default Timezone</label>
                    <Input value={timezone} onChange={(e) => setTimezone(e.target.value)} required />
                  </div>
                </div>
              )}

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting
                  ? "Authenticating..."
                  : mode === "login"
                  ? "Sign In"
                  : "Create Company Workspace"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default function AuthPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">Loading authentication...</div>}>
      <AuthPageContent />
    </Suspense>
  );
}
