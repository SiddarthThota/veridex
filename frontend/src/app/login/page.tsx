"use client";

/**
 * Authentication / Login Page for VERIDEX (Phase 9.2).
 *
 * Implements:
 * - Enterprise SecOps dark-first login form.
 * - Same-origin POST to /api/auth/login with CSRF header.
 * - Session expiration alert when query string contains ?expired=true.
 * - Automatic role-aware post-login redirect via getDefaultLandingRoute().
 * - Suspense boundary for Next.js App Router client parameter hydration.
 */

import React, { useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/components/auth/auth-context";
import { getDefaultLandingRoute, canAccessPage, normalizePath } from "@/lib/permissions";
import { EyeIcon, EyeOffIcon } from "@/components/ui/icons";
import type { UserRole } from "@/types/auth";

const QA_DEMO_ACCOUNTS = [
  { role: "ADMIN" as UserRole, label: "Admin", email: "admin@veridex.internal", badge: "bg-indigo-500/20 text-indigo-300 border-indigo-500/30" },
  { role: "SECURITY_ANALYST" as UserRole, label: "Analyst", email: "analyst@veridex.internal", badge: "bg-cyan-500/20 text-cyan-300 border-cyan-500/30" },
  { role: "AUDITOR" as UserRole, label: "Auditor", email: "auditor@veridex.internal", badge: "bg-amber-500/20 text-amber-300 border-amber-500/30" },
  { role: "AGENT_OPERATOR" as UserRole, label: "Operator", email: "operator@veridex.internal", badge: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" },
  { role: "VIEWER" as UserRole, label: "Viewer", email: "viewer@veridex.internal", badge: "bg-purple-500/20 text-purple-300 border-purple-500/30" },
];

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { login: setAuthSession } = useAuth();
  const isExpired = searchParams.get("expired") === "true";
  const isRegistered = searchParams.get("registered") === "true";
  const isReset = searchParams.get("reset") === "true";
  const redirectParam = searchParams.get("next") || searchParams.get("redirect");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fillCredentials = (qaEmail: string) => {
    setEmail(qaEmail);
    setPassword("AdminPass123!");
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
        },
        body: JSON.stringify({ email, password }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        const errorMsg =
          typeof data.error === "string"
            ? data.error
            : data.error?.message || data.detail || "Invalid credentials or authentication failure.";
        setError(errorMsg);
        setLoading(false);
        return;
      }

      // Immediately establish the authenticated user context in AuthProvider before navigation
      if (data.user) {
        await setAuthSession(data.user);
      }

      // Successful login - retrieve assigned role
      const userRole = data.user?.role as UserRole | undefined;

      // Determine appropriate post-login route
      let targetRoute = getDefaultLandingRoute(userRole);

      // If a specific redirect target was requested, validate and normalize safely
      if (redirectParam) {
        const normalizedRedirect = normalizePath(redirectParam);
        if (
          normalizedRedirect &&
          normalizedRedirect !== "/" &&
          canAccessPage(userRole, normalizedRedirect)
        ) {
          targetRoute = normalizedRedirect;
        }
      }

      router.push(targetRoute);
      router.refresh();
    } catch {
      setError("Unable to connect to authentication service. Please verify that the backend is running.");
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-md p-8 bg-gray-900/90 border border-gray-800 rounded-2xl shadow-2xl backdrop-blur-md">
      {/* Brand Header */}
      <div className="text-center mb-8">
        <div className="inline-flex w-12 h-12 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-600 to-cyan-500 items-center justify-center text-white font-bold text-xl shadow-lg shadow-indigo-500/30 mb-3">
          V
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-100">VERIDEX</h1>
        <p className="text-xs text-gray-400 mt-1 uppercase tracking-wider font-mono">
          AI Agent Governance Platform
        </p>
      </div>

      {/* Session Expired Banner */}
      {isExpired && (
        <div
          role="alert"
          className="mb-6 p-3.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs flex items-start gap-2.5"
        >
          <span className="text-amber-400 text-sm leading-none mt-0.5">⚠️</span>
          <span>Your session has expired for security. Please authenticate to continue.</span>
        </div>
      )}

      {/* Account Created Banner */}
      {isRegistered && (
        <div
          role="alert"
          className="mb-6 p-3.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-start gap-2.5"
        >
          <span className="text-emerald-400 text-sm leading-none mt-0.5">✓</span>
          <span>Account created successfully! Please sign in with your credentials.</span>
        </div>
      )}

      {/* Password Reset Success Banner */}
      {isReset && (
        <div
          role="alert"
          className="mb-6 p-3.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-start gap-2.5"
        >
          <span className="text-emerald-400 text-sm leading-none mt-0.5">✓</span>
          <span>Password updated successfully! Please sign in with your new password.</span>
        </div>
      )}

      {/* Error Alert */}
      {error && (
        <div
          role="alert"
          className="mb-6 p-3.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-start gap-2.5"
        >
          <span className="text-rose-400 text-sm leading-none mt-0.5">⚠️</span>
          <span>{error}</span>
        </div>
      )}

      {/* Form */}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="email" className="block text-xs font-medium text-gray-300 mb-1.5">
            Work Email
          </label>
          <input
            id="email"
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="analyst@veridex.internal"
            className="w-full px-3.5 py-2.5 bg-gray-950 border border-gray-800 rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
          />
        </div>

        <div>
          <label htmlFor="password" className="block text-xs font-medium text-gray-300 mb-1.5">
            Password
          </label>
          <div className="relative">
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              className="w-full px-3.5 py-2.5 pr-10 bg-gray-950 border border-gray-800 rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-gray-200"
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? <EyeOffIcon className="w-4 h-4" /> : <EyeIcon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        <div className="flex items-center justify-between text-xs pt-1">
          <label className="flex items-center gap-2 cursor-pointer text-gray-400 hover:text-gray-300 select-none">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              className="w-3.5 h-3.5 rounded-sm bg-gray-950 border-gray-800 text-indigo-600 focus:ring-indigo-500"
            />
            <span>Remember session</span>
          </label>
          <Link href="/forgot-password" className="text-indigo-400 hover:text-indigo-300 transition-colors">
            Forgot password?
          </Link>
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full mt-6 py-2.5 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm transition-colors shadow-md shadow-indigo-600/20 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-gray-950 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
        >
          {loading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Authenticating...</span>
            </>
          ) : (
            <span>Sign In to Console</span>
          )}
        </button>

        {/* Create account link */}
        <div className="text-center text-xs text-gray-400 pt-2">
          Don&apos;t have an account?{" "}
          <Link href="/register" className="text-indigo-400 hover:text-indigo-300 font-medium hover:underline">
            Create account
          </Link>
        </div>
      </form>

      {/* Quick QA Role Login Buttons (non-production only) */}
      {process.env.NODE_ENV !== "production" && (
        <div className="mt-6 pt-5 border-t border-gray-800/80">
          <div className="flex items-center justify-between mb-2">
            <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider font-mono">
              QA Quick Access
            </p>
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-800 text-gray-400 border border-gray-700">
              DEV / TEST
            </span>
          </div>
          <div className="grid grid-cols-5 gap-1.5">
            {QA_DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.role}
                type="button"
                onClick={() => fillCredentials(acc.email)}
                title={`Load credentials for ${acc.role} (${acc.email})`}
                className={`px-1.5 py-1.5 rounded-md text-[10px] font-mono font-medium border text-center transition-opacity hover:opacity-100 opacity-80 ${acc.badge}`}
              >
                {acc.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Security notice footer */}
      <div className="mt-6 text-center">
        <p className="text-[11px] text-gray-500">
          Governed by VERIDEX AI Policy Engine. All authentication events and session tokens are
          cryptographically audited.
        </p>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-radial from-gray-900 via-gray-950 to-black">
      <Suspense
        fallback={
          <div className="w-full max-w-md p-8 bg-gray-900 border border-gray-800 rounded-2xl text-center text-gray-400 text-sm">
            Loading authentication portal...
          </div>
        }
      >
        <LoginForm />
      </Suspense>
    </div>
  );
}
