"use client";

/**
 * Forgot Password Page for VERIDEX.
 *
 * Implements:
 * - Email input for self-service password recovery.
 * - Same-origin POST to /api/auth/forgot-password with CSRF token.
 * - Enumeration-resistant feedback banner.
 * - Developer-friendly note regarding local test mail adapter logs.
 */

import React, { useState } from "react";
import Link from "next/link";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const response = await fetch("/api/auth/forgot-password", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
        },
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      });

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        setError(data.error || "Unable to process password reset request.");
        setLoading(false);
        return;
      }

      setSubmitted(true);
      setLoading(false);
    } catch {
      setError("Unable to communicate with authentication service.");
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-radial from-gray-900 via-gray-950 to-black">
      <div className="w-full max-w-md p-8 bg-gray-900/90 border border-gray-800 rounded-2xl shadow-2xl backdrop-blur-md">
        {/* Brand Header */}
        <div className="text-center mb-6">
          <div className="inline-flex w-12 h-12 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-600 to-cyan-500 items-center justify-center text-white font-bold text-xl shadow-lg shadow-indigo-500/30 mb-3">
            V
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-100">Reset Password</h1>
          <p className="text-xs text-gray-400 mt-1 uppercase tracking-wider font-mono">
            VERIDEX Account Recovery
          </p>
        </div>

        {submitted ? (
          <div className="space-y-4">
            <div className="p-4 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs leading-relaxed">
              <p className="font-semibold text-emerald-200 mb-1">Check Your Email</p>
              If an account with that email address exists, instructions and a single-use secure reset link have been dispatched. The reset link is valid for 15 minutes.
            </div>

            <div className="p-3 rounded-lg bg-gray-950/70 border border-gray-800/80 text-[11px] font-mono text-gray-400">
              <span className="text-indigo-400 font-semibold">[Dev / Test Environment]</span> Check the backend application terminal logs for the test mail adapter reset link.
            </div>

            <div className="pt-2 text-center">
              <Link
                href="/login"
                className="inline-block w-full py-2.5 px-4 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-200 text-sm font-medium transition-colors text-center"
              >
                Back to Sign In
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <p className="text-xs text-gray-300 leading-relaxed">
              Enter the email address associated with your VERIDEX account. We will issue a cryptographically signed reset token.
            </p>

            {error && (
              <div
                role="alert"
                className="p-3.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-start gap-2.5"
              >
                <span className="text-rose-400 text-sm leading-none mt-0.5">⚠️</span>
                <span>{error}</span>
              </div>
            )}

            <div>
              <label htmlFor="email" className="block text-xs font-medium text-gray-300 mb-1.5">
                Work Email Address
              </label>
              <input
                id="email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="analyst@enterprise.com"
                className="w-full px-3.5 py-2.5 bg-gray-950 border border-gray-800 rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
              />
            </div>

            <button
              type="submit"
              disabled={loading || !email}
              className="w-full mt-4 py-2.5 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm transition-colors shadow-md shadow-indigo-600/20 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-gray-950 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
            >
              {loading ? (
                <>
                  <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Sending Instructions...</span>
                </>
              ) : (
                <span>Send Reset Link</span>
              )}
            </button>

            <div className="pt-2 text-center text-xs text-gray-400">
              Remember your password?{" "}
              <Link href="/login" className="text-indigo-400 hover:text-indigo-300 font-medium hover:underline">
                Sign in
              </Link>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
