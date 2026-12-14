"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  Brain,
  Building2,
  Calendar,
  CheckSquare,
  CreditCard,
  FileSpreadsheet,
  Inbox,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Mail,
  Menu,
  MessageSquare,
  OctagonAlert,
  Phone,
  Plug,
  ScrollText,
  Settings,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ALL_25_MODULES } from "@/lib/navigation";
import type { OverviewResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge, Button, InlineAlert } from "./ui/primitives";

const ICON_MAP: Record<number, React.ComponentType<{ className?: string }>> = {
  1: LayoutDashboard,
  2: Sparkles,
  3: Calendar,
  4: Building2,
  5: Bot,
  6: Target,
  7: Users,
  8: Building2,
  9: Users,
  10: Inbox,
  11: Mail,
  12: MessageSquare,
  13: Phone,
  14: Calendar,
  15: Activity,
  16: ListChecks,
  17: CheckSquare,
  18: Brain,
  19: FileSpreadsheet,
  20: TrendingUp,
  21: Plug,
  22: CreditCard,
  23: ShieldCheck,
  24: ScrollText,
  25: Settings,
};

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace(`/auth?next=${encodeURIComponent(pathname || "/")}`);
    }
  }, [loading, user, router, pathname]);

  const overviewQuery = useQuery({
    queryKey: ["workspace-overview"],
    queryFn: () => apiFetch<OverviewResponse>("/api/v1/workspace/overview"),
    enabled: Boolean(user),
  });

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="rounded-lg border border-slate-200 bg-white px-6 py-4 text-sm text-slate-600 shadow-sm">
          Verifying workspace session...
        </div>
      </div>
    );
  }

  const phase1Items = ALL_25_MODULES.filter((m) => m.group === "phase1");
  const phase2Items = ALL_25_MODULES.filter((m) => m.group === "phase2");
  const futureItems = ALL_25_MODULES.filter((m) => m.group === "future");

  const renderNav = (onNavigate?: () => void) => (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-200 px-4 py-4">
        <Link href="/" onClick={onNavigate} className="block">
          <p className="text-xs font-semibold uppercase tracking-wider text-blue-700">AI Sales Department</p>
          <p className="mt-0.5 text-sm font-semibold text-slate-900">Operations Console</p>
        </Link>
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        <div>
          <p className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Phase 1 Foundation
          </p>
          <ul className="space-y-0.5">
            {phase1Items.map((item) => {
              const Icon = ICON_MAP[item.number] || LayoutDashboard;
              const active = pathname === item.href;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex items-center justify-between rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-blue-50 text-blue-800"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    )}
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className="h-4 w-4 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>

        <div>
          <p className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Sales Workflow (Phase 2)
          </p>
          <ul className="space-y-0.5">
            {phase2Items.map((item) => {
              const Icon = ICON_MAP[item.number] || LayoutDashboard;
              const active = pathname === item.href;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex items-center justify-between rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-blue-50 text-blue-800"
                        : "text-slate-700 hover:bg-slate-100 hover:text-slate-900"
                    )}
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className="h-4 w-4 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.phaseLabel.includes("MOCK") && (
                      <span className="ml-2 shrink-0 rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                        MOCK
                      </span>
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>

        <div>
          <p className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Upcoming Phases
          </p>
          <ul className="space-y-0.5">
            {futureItems.map((item) => {
              const Icon = ICON_MAP[item.number] || LayoutDashboard;
              const active = pathname === item.href;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex items-center justify-between rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                      active
                        ? "bg-slate-200 text-slate-900"
                        : "text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                    )}
                  >
                    <span className="flex items-center gap-2 truncate">
                      <Icon className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </span>
                    <span className="ml-2 shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                      {item.phaseLabel}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      </nav>

      <div className="border-t border-slate-200 p-3">
        <div className="rounded-md bg-slate-50 p-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-xs font-medium text-slate-900">{user.full_name}</span>
            <Badge tone="blue">{user.role}</Badge>
          </div>
          <p className="mt-0.5 truncate text-[11px] text-slate-500">{user.email}</p>
        </div>
        <div className="mt-2 flex gap-2">
          <Link href="/onboarding" onClick={onNavigate} className="flex-1">
            <Button variant="outline" size="sm" className="w-full">
              Onboarding
            </Button>
          </Link>
          <Button
            variant="ghost"
            size="sm"
            onClick={async () => {
              await logout();
              router.replace("/auth");
            }}
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white lg:block">
        <div className="sticky top-0 h-screen">{renderNav()}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-72 bg-white shadow-xl">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
            {renderNav(() => setMobileOpen(false))}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold text-slate-900 sm:text-lg">{title}</h1>
              {subtitle && <p className="truncate text-xs text-slate-500">{subtitle}</p>}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {overviewQuery.data && (
              <>
                <Badge tone="slate">{overviewQuery.data.operating_mode}</Badge>
                <Link href="/compliance">
                  <Badge tone={overviewQuery.data.global_kill_switch ? "rose" : "emerald"}>
                    {overviewQuery.data.global_kill_switch ? "KILL SWITCH ON" : "Safety Gate Ready"}
                  </Badge>
                </Link>
              </>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-4 sm:p-6">
          {overviewQuery.data?.global_kill_switch && (
            <InlineAlert
              tone="error"
              title="Emergency Kill Switch Active"
              message="All external outreach and calling paths are currently blocked. Manage kill switches in Compliance Center."
            />
          )}
          {overviewQuery.data && !overviewQuery.data.company_onboarded && pathname !== "/onboarding" && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <div>
                <p className="font-medium">Company onboarding not completed</p>
                <p className="text-xs text-amber-800">
                  Add your company details and offerings so the AI Sales Director and Company Brain have grounded facts.
                </p>
              </div>
              <Link href="/onboarding">
                <Button size="sm" variant="outline">
                  Complete Onboarding
                </Button>
              </Link>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
