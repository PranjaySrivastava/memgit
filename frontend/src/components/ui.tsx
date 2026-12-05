"use client";

import { Loader2, PlugZap } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "danger" | "ghost";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-canvas hover:bg-accent/90",
  secondary: "border border-subtle bg-elevated text-primary hover:border-focus/60",
  danger: "bg-poisoned text-white hover:bg-poisoned/90",
  ghost: "text-secondary hover:bg-elevated hover:text-primary",
};

export function Button({
  variant = "secondary",
  loading = false,
  className = "",
  children,
  disabled,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button
      type="button"
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Card({
  title,
  icon,
  actions,
  className = "",
  children,
}: {
  title?: ReactNode;
  icon?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={`rounded-card border border-subtle bg-surface ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-subtle px-4 py-3">
          <h2 className="flex items-center gap-2 text-[15px] font-semibold">
            {icon}
            {title}
          </h2>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export type Tone = "verified" | "poisoned" | "rebuilt" | "derived" | "accent" | "muted";

const TONES: Record<Tone, string> = {
  verified: "border-verified/40 bg-verified/10 text-verified",
  poisoned: "border-poisoned/40 bg-poisoned/10 text-poisoned",
  rebuilt: "border-rebuilt/40 bg-rebuilt/10 text-rebuilt",
  derived: "border-derived/40 bg-derived/10 text-derived",
  accent: "border-accent/40 bg-accent/10 text-accent",
  muted: "border-subtle bg-elevated text-secondary",
};

export function Badge({
  tone = "muted",
  mono = false,
  className = "",
  children,
}: {
  tone?: Tone;
  mono?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${mono ? "font-mono" : ""} ${TONES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

/** Shown when a backend route this panel relies on is missing or unreachable. */
export function EndpointNotice({ message }: { message: string }) {
  return (
    <div
      role="status"
      className="flex items-start gap-2 rounded-md border border-rebuilt/30 bg-rebuilt/5 px-3 py-2 text-[13px] text-rebuilt"
    >
      <PlugZap className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <span>{message}</span>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-[13px] text-muted">{children}</p>;
}

export function factTone(status: string, rebuilt: boolean): Tone {
  if (status === "revoked") return "poisoned";
  if (rebuilt) return "rebuilt";
  return "verified";
}
