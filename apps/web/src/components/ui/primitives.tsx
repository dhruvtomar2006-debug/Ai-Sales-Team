import React from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("rounded-lg border border-slate-200 bg-white text-slate-950 shadow-sm", className)}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-col space-y-1.5 border-b border-slate-100 px-5 py-4", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold leading-none tracking-tight text-slate-900", className)} {...props} />;
}

export function CardDescription({ className, ...props }: React.HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("text-xs text-slate-500", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)} {...props} />;
}

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "danger" | "ghost";
  size?: "sm" | "md";
}

export function Button({ className, variant = "primary", size = "md", type = "button", ...props }: ButtonProps) {
  const variants = {
    primary: "bg-blue-700 text-white hover:bg-blue-800 border-transparent",
    secondary: "bg-slate-100 text-slate-900 hover:bg-slate-200 border-slate-200",
    outline: "bg-white text-slate-700 hover:bg-slate-50 border-slate-300",
    danger: "bg-rose-600 text-white hover:bg-rose-700 border-transparent",
    ghost: "bg-transparent text-slate-700 hover:bg-slate-100 border-transparent",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-4 text-sm",
  };
  return (
    <button
      type={type}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md border font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:pointer-events-none disabled:opacity-50",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    />
  );
}

export function Input({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600 disabled:cursor-not-allowed disabled:bg-slate-50",
        className
      )}
      {...props}
    />
  );
}

export function Textarea({ className, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        "flex min-h-[88px] w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600 disabled:cursor-not-allowed disabled:bg-slate-50",
        className
      )}
      {...props}
    />
  );
}

export function Select({ className, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600",
        className
      )}
      {...props}
    />
  );
}

export function Badge({
  children,
  tone = "slate",
  className,
}: {
  children: React.ReactNode;
  tone?: "slate" | "blue" | "emerald" | "amber" | "rose";
  className?: string;
}) {
  const tones = {
    slate: "bg-slate-100 text-slate-700 border-slate-200",
    blue: "bg-blue-50 text-blue-700 border-blue-200",
    emerald: "bg-emerald-50 text-emerald-700 border-emerald-200",
    amber: "bg-amber-50 text-amber-800 border-amber-200",
    rose: "bg-rose-50 text-rose-700 border-rose-200",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toUpperCase();
  if (normalized === "ACTIVE" || normalized === "CONNECTED" || normalized === "APPROVED" || normalized === "ALLOW") {
    return <Badge tone="emerald">{status}</Badge>;
  }
  if (normalized === "MOCK-ONLY" || normalized === "MOCKED" || normalized === "NEEDS_APPROVAL" || normalized === "PENDING") {
    return <Badge tone="amber">{status}</Badge>;
  }
  if (normalized === "NEEDS-PROVIDER" || normalized === "DISCONNECTED" || normalized === "REGISTERED") {
    return <Badge tone="blue">{status}</Badge>;
  }
  if (normalized === "DISABLED-BY-POLICY" || normalized === "DENY" || normalized === "REJECTED" || normalized === "BLOCKED") {
    return <Badge tone="rose">{status}</Badge>;
  }
  return <Badge tone="slate">{status}</Badge>;
}

export function InlineAlert({
  tone,
  title,
  message,
}: {
  tone: "error" | "success" | "warning" | "info";
  title?: string;
  message: string;
}) {
  const styles = {
    error: "border-rose-200 bg-rose-50 text-rose-900",
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    info: "border-blue-200 bg-blue-50 text-blue-900",
  };
  return (
    <div className={cn("rounded-md border px-4 py-3 text-sm", styles[tone])} role="alert">
      {title && <p className="font-semibold">{title}</p>}
      <p className={title ? "mt-0.5 text-xs opacity-90" : "text-sm"}>{message}</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  phaseBadge,
  action,
}: {
  title: string;
  description: string;
  phaseBadge?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      {phaseBadge && (
        <div className="mb-3">
          <Badge tone="blue">{phaseBadge}</Badge>
        </div>
      )}
      <h3 className="text-base font-semibold text-slate-900">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-slate-500">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
