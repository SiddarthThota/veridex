"use client";

/**
 * Public Email Verification Screen.
 *
 * Route: /verify-email
 * Query Params: ?token=<token>
 *
 * Verifies email verification tokens against BFF POST /api/auth/verify-email.
 */

import React, { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

function VerifyEmailContent() {
  const searchParams = useSearchParams();
  const tokenFromUrl = searchParams.get("token") || "";

  const [token, setToken] = useState(tokenFromUrl);
  const [status, setStatus] = useState<"idle" | "verifying" | "success" | "error">(
    tokenFromUrl ? "verifying" : "idle"
  );
  const [message, setMessage] = useState<string | null>(null);
  const [resendEmail, setResendEmail] = useState("");
  const [resendStatus, setResendStatus] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [resendMessage, setResendMessage] = useState<string | null>(null);

  useEffect(() => {
    if (tokenFromUrl) {
      verifyToken(tokenFromUrl);
    }
  }, [tokenFromUrl]);

  async function verifyToken(verifyTokenStr: string) {
    setStatus("verifying");
    setMessage(null);
    try {
      const res = await fetch("/api/auth/verify-email", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({ token: verifyTokenStr.trim() }),
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus("error");
        setMessage(data.error || "Failed to verify email address. The token may be expired or invalid.");
      } else {
        setStatus("success");
        setMessage(data.message || "Your email address has been successfully verified!");
      }
    } catch {
      setStatus("error");
      setMessage("Unable to contact verification server. Please try again.");
    }
  }

  async function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token.trim()) return;
    await verifyToken(token);
  }

  async function handleResend(e: React.FormEvent) {
    e.preventDefault();
    if (!resendEmail.trim()) return;
    setResendStatus("sending");
    setResendMessage(null);
    try {
      const res = await fetch("/api/auth/resend-verification", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({ email: resendEmail.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setResendStatus("error");
        setResendMessage(data.error || "Failed to resend verification email.");
      } else {
        setResendStatus("sent");
        setResendMessage(data.message || "Verification email dispatched if account exists.");
      }
    } catch {
      setResendStatus("error");
      setResendMessage("Network error. Please try again.");
    }
  }

  return (
    <div className="min-h-screen bg-gray-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="flex items-center justify-center gap-2 mb-2">
          <div className="w-9 h-9 rounded-lg bg-indigo-600 flex items-center justify-center text-white font-bold text-lg shadow-lg shadow-indigo-500/30">
            V
          </div>
          <span className="text-2xl font-bold tracking-tight text-white font-mono">
            VERIDEX
          </span>
        </div>
        <h2 className="mt-4 text-xl font-bold text-gray-100 tracking-tight">
          Email Verification
        </h2>
        <p className="mt-1 text-xs text-gray-400">
          Enterprise AI Agent Governance & Audit Platform
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-gray-900/90 border border-gray-800 rounded-2xl p-6 sm:p-8 shadow-2xl backdrop-blur-md">
          {status === "verifying" && (
            <div className="text-center py-6">
              <div className="w-12 h-12 border-4 border-indigo-500/20 border-t-indigo-500 rounded-full animate-spin mx-auto mb-4" />
              <p className="text-sm font-medium text-gray-200">
                Verifying your email address...
              </p>
              <p className="text-xs text-gray-500 mt-1">
                Please wait while we validate your token with the security service.
              </p>
            </div>
          )}

          {status === "success" && (
            <div className="text-center py-6">
              <div className="w-12 h-12 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 flex items-center justify-center mx-auto mb-4">
                <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <h3 className="text-base font-semibold text-emerald-300">Verification Complete</h3>
              <p className="text-xs text-gray-300 mt-2">{message}</p>
              <div className="mt-6">
                <Link
                  href="/login?verified=true"
                  className="w-full inline-flex justify-center items-center py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-500 shadow-md transition-colors"
                >
                  Proceed to Sign In
                </Link>
              </div>
            </div>
          )}

          {status === "error" && (
            <div className="py-4">
              <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs mb-6">
                <p className="font-semibold mb-1">Verification Failed</p>
                <p>{message}</p>
              </div>

              {/* Resend Verification Form */}
              <div className="border-t border-gray-800 pt-5">
                <h4 className="text-xs font-semibold text-gray-300 mb-2">
                  Request a New Verification Link
                </h4>
                {resendMessage && (
                  <p
                    className={`text-xs mb-3 p-2.5 rounded-lg border ${
                      resendStatus === "error"
                        ? "text-rose-300 bg-rose-500/10 border-rose-500/20"
                        : "text-emerald-300 bg-emerald-500/10 border-emerald-500/20"
                    }`}
                  >
                    {resendMessage}
                  </p>
                )}
                <form onSubmit={handleResend} className="space-y-3">
                  <input
                    type="email"
                    required
                    placeholder="name@company.com"
                    value={resendEmail}
                    onChange={(e) => setResendEmail(e.target.value)}
                    className="w-full px-3.5 py-2.5 text-xs bg-gray-950 border border-gray-800 rounded-xl text-white placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500"
                  />
                  <button
                    type="submit"
                    disabled={resendStatus === "sending"}
                    className="w-full py-2 px-3 text-xs font-semibold rounded-xl bg-gray-800 hover:bg-gray-700 text-gray-200 border border-gray-700 transition-colors disabled:opacity-50"
                  >
                    {resendStatus === "sending" ? "Dispatching..." : "Send Verification Email"}
                  </button>
                </form>
              </div>

              <div className="mt-6 text-center">
                <Link href="/login" className="text-xs text-gray-400 hover:text-white transition-colors">
                  Return to Sign In
                </Link>
              </div>
            </div>
          )}

          {status === "idle" && (
            <div>
              <p className="text-xs text-gray-400 mb-4 leading-relaxed">
                Enter the email verification token provided in your welcome email to activate your account.
              </p>
              <form onSubmit={handleManualSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-gray-300 mb-1.5">
                    Verification Token
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="Enter token string"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    className="w-full px-3.5 py-2.5 text-xs bg-gray-950 border border-gray-800 rounded-xl text-white placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full py-2.5 px-4 text-xs font-semibold rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white transition-colors shadow-md"
                >
                  Verify Account
                </button>
              </form>
              <div className="mt-6 text-center">
                <Link href="/login" className="text-xs text-gray-400 hover:text-white transition-colors">
                  Return to Sign In
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-gray-950 flex items-center justify-center">
          <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
        </div>
      }
    >
      <VerifyEmailContent />
    </Suspense>
  );
}
