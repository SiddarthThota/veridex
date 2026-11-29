"use client";

/**
 * Reset Password Page for VERIDEX.
 *
 * Implements:
 * - Single-use token confirmation form.
 * - Same-origin POST to /api/auth/reset-password with CSRF token.
 * - Password complexity enforcement.
 * - Redirect to /login?reset=true upon successful reset.
 */

import React, { useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { EyeIcon, EyeOffIcon } from "@/components/ui/icons";

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialToken = searchParams.get("token") || "";

  const [token, setToken] = useState(initialToken);
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const hasMinLength = password.length >= 8;
  const hasUppercase = /[A-Z]/.test(password);
  const hasLowercase = /[a-z]/.test(password);
  const hasNumber = /[0-9]/.test(password);
  const hasSpecial = /[^A-Za-z0-9]/.test(password);
  const passwordsMatch = password.length > 0 && password === passwordConfirm;
  const isValid =
    token.trim().length > 0 &&
    hasMinLength &&
    hasUppercase &&
    hasLowercase &&
    hasNumber &&
    passwordsMatch;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!isValid) {
      setError("Please ensure all password criteria are satisfied and passwords match.");
      return;
    }

    setLoading(true);

    try {
      const response = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
        },
        body: JSON.stringify({
          token: token.trim(),
          new_password: password,
          new_password_confirm: passwordConfirm,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        setError(data.error || "Failed to reset password. The link may have expired.");
        setLoading(false);
        return;
      }

      // Success -> Redirect to login with confirmation
      router.push("/login?reset=true");
    } catch {
      setError("Unable to communicate with password reset service.");
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-md p-8 bg-gray-900/90 border border-gray-800 rounded-2xl shadow-2xl backdrop-blur-md">
      {/* Brand Header */}
      <div className="text-center mb-6">
        <div className="inline-flex w-12 h-12 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-600 to-cyan-500 items-center justify-center text-white font-bold text-xl shadow-lg shadow-indigo-500/30 mb-3">
          V
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-100">Set New Password</h1>
        <p className="text-xs text-gray-400 mt-1 uppercase tracking-wider font-mono">
          Cryptographic Reset Verification
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-5 p-3.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-start gap-2.5"
        >
          <span className="text-rose-400 text-sm leading-none mt-0.5">⚠️</span>
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="token" className="block text-xs font-medium text-gray-300 mb-1.5">
            Reset Token
          </label>
          <input
            id="token"
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste your reset token here"
            className="w-full px-3.5 py-2 bg-gray-950 border border-gray-800 rounded-lg text-xs font-mono text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
          />
        </div>

        <div>
          <label htmlFor="password" className="block text-xs font-medium text-gray-300 mb-1.5">
            New Password
          </label>
          <div className="relative">
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              required
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              className="w-full px-3.5 py-2 pr-10 bg-gray-950 border border-gray-800 rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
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

        <div>
          <label htmlFor="passwordConfirm" className="block text-xs font-medium text-gray-300 mb-1.5">
            Confirm New Password
          </label>
          <div className="relative">
            <input
              id="passwordConfirm"
              type={showConfirmPassword ? "text" : "password"}
              required
              autoComplete="new-password"
              value={passwordConfirm}
              onChange={(e) => setPasswordConfirm(e.target.value)}
              placeholder="••••••••••••"
              className="w-full px-3.5 py-2 pr-10 bg-gray-950 border border-gray-800 rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
            />
            <button
              type="button"
              onClick={() => setShowConfirmPassword((prev) => !prev)}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-gray-200"
              aria-label={showConfirmPassword ? "Hide password" : "Show password"}
            >
              {showConfirmPassword ? <EyeOffIcon className="w-4 h-4" /> : <EyeIcon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Password Strength Requirements */}
        <div className="p-3 bg-gray-950/70 border border-gray-800/80 rounded-lg space-y-1.5 text-[11px] font-mono">
          <p className="text-gray-400 font-medium uppercase tracking-wider text-[10px]">
            Password Security Requirements
          </p>
          <div className="grid grid-cols-2 gap-1 text-gray-400">
            <div className={hasMinLength ? "text-emerald-400" : "text-gray-500"}>
              {hasMinLength ? "✓" : "○"} 8+ Characters
            </div>
            <div className={hasUppercase ? "text-emerald-400" : "text-gray-500"}>
              {hasUppercase ? "✓" : "○"} Uppercase (A-Z)
            </div>
            <div className={hasLowercase ? "text-emerald-400" : "text-gray-500"}>
              {hasLowercase ? "✓" : "○"} Lowercase (a-z)
            </div>
            <div className={hasNumber ? "text-emerald-400" : "text-gray-500"}>
              {hasNumber ? "✓" : "○"} Number (0-9)
            </div>
            <div className={hasSpecial ? "text-emerald-400" : "text-gray-500"}>
              {hasSpecial ? "✓" : "○"} Special character
            </div>
            <div className={passwordsMatch ? "text-emerald-400" : "text-gray-500"}>
              {passwordsMatch ? "✓" : "○"} Passwords match
            </div>
          </div>
        </div>

        <button
          type="submit"
          disabled={loading || !isValid}
          className="w-full mt-4 py-2.5 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm transition-colors shadow-md shadow-indigo-600/20 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-gray-950 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
        >
          {loading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Updating Password...</span>
            </>
          ) : (
            <span>Update Password</span>
          )}
        </button>
      </form>

      <div className="mt-6 text-center text-xs text-gray-400">
        <Link href="/login" className="text-indigo-400 hover:text-indigo-300 font-medium hover:underline">
          Return to Sign in
        </Link>
      </div>
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-radial from-gray-900 via-gray-950 to-black">
      <Suspense
        fallback={
          <div className="w-full max-w-md p-8 bg-gray-900 border border-gray-800 rounded-2xl text-center text-gray-400 text-sm">
            Loading reset portal...
          </div>
        }
      >
        <ResetPasswordForm />
      </Suspense>
    </div>
  );
}
