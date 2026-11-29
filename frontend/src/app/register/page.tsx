"use client";

/**
 * Public User Registration Page for VERIDEX.
 *
 * Implements:
 * - Enterprise SecOps dark registration form.
 * - Same-origin POST to /api/auth/register with CSRF header.
 * - Dynamic password requirements checklist.
 * - Invitation token support (?invite=<token>&email=<email>).
 * - Safe default VIEWER role assignment notification.
 * - Email verification dispatched state.
 */

import React, { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { EyeIcon, EyeOffIcon } from "@/components/ui/icons";

function RegisterContent() {
  const searchParams = useSearchParams();
  const [inviteToken, setInviteToken] = useState(searchParams.get("invite") || "");
  const emailParam = searchParams.get("email") || "";

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState(emailParam);
  const [organizationName, setOrganizationName] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registeredSuccess, setRegisteredSuccess] = useState(false);
  const [emailDelivered, setEmailDelivered] = useState(true);
  const [deliveryMessage, setDeliveryMessage] = useState<string | null>(null);

  // Invitation token validation state
  const [inviteValidating, setInviteValidating] = useState(false);
  const [inviteValid, setInviteValid] = useState<boolean | null>(null);
  const [inviteOrgName, setInviteOrgName] = useState<string>("");
  const [inviteRole, setInviteRole] = useState<string>("");
  const [inviteError, setInviteError] = useState<string | null>(null);

  useEffect(() => {
    if (inviteToken) {
      setInviteValidating(true);
      fetch(`/api/auth/invitations/${encodeURIComponent(inviteToken)}`)
        .then((res) => res.json())
        .then((data) => {
          setInviteValidating(false);
          if (data.valid) {
            setInviteValid(true);
            setInviteOrgName(data.organization_name || "Your Organization");
            setInviteRole(data.role || "Member");
            if (data.email) {
              setEmail(data.email);
            }
          } else {
            setInviteValid(false);
            setInviteError(data.reason || "This invitation link is invalid or has expired.");
          }
        })
        .catch(() => {
          setInviteValidating(false);
          setInviteValid(false);
          setInviteError("Could not verify invitation token. You may proceed with individual registration.");
        });
    } else {
      setInviteValid(null);
      setInviteError(null);
      if (emailParam) {
        setEmail(emailParam);
      }
    }
  }, [inviteToken, emailParam]);

  // Password rules evaluation
  const hasMinLength = password.length >= 8;
  const hasUppercase = /[A-Z]/.test(password);
  const hasLowercase = /[a-z]/.test(password);
  const hasNumber = /[0-9]/.test(password);
  const hasSpecial = /[^A-Za-z0-9]/.test(password);
  const passwordsMatch = password.length > 0 && password === passwordConfirm;
  const isFormValid =
    displayName.trim().length > 0 &&
    email.trim().length > 0 &&
    hasMinLength &&
    hasUppercase &&
    hasLowercase &&
    hasNumber &&
    hasSpecial &&
    passwordsMatch;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!isFormValid) {
      setError("Please ensure all requirements and matching passwords are met.");
      return;
    }

    setLoading(true);

    try {
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
          Accept: "application/json",
        },
        body: JSON.stringify({
          display_name: displayName.trim(),
          email: email.trim().toLowerCase(),
          organization_name: !inviteToken ? (organizationName.trim() || undefined) : undefined,
          invitation_token: inviteToken.trim() || undefined,
          password,
          password_confirm: passwordConfirm,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        setError(data.error || "Failed to create account. Please try again.");
        setLoading(false);
        return;
      }

      const isDelivered = data.email_delivered !== false;
      setEmailDelivered(isDelivered);
      setDeliveryMessage(data.message || null);
      setRegisteredSuccess(true);
      setLoading(false);
    } catch {
      setError("Unable to connect to registration service. Please verify your connection.");
      setLoading(false);
    }
  };

  if (registeredSuccess) {
    return (
      <div className="min-h-screen flex items-center justify-center p-4 bg-radial from-gray-900 via-gray-950 to-black">
        <div className="w-full max-w-md p-8 bg-gray-900/90 border border-gray-800 rounded-2xl shadow-2xl backdrop-blur-md text-center">
          <div
            className={`w-14 h-14 rounded-full flex items-center justify-center mx-auto mb-4 ${
              emailDelivered
                ? "bg-indigo-500/10 border border-indigo-500/30 text-indigo-400"
                : "bg-amber-500/10 border border-amber-500/30 text-amber-400"
            }`}
          >
            {emailDelivered ? (
              <svg className="w-7 h-7" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
              </svg>
            ) : (
              <svg className="w-7 h-7" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            )}
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Account Created</h2>
          <p
            className={`text-xs font-medium mt-1 ${
              emailDelivered ? "text-indigo-300" : "text-amber-300"
            }`}
          >
            {emailDelivered ? "Verification Dispatched" : "Verification Email Delivery Notice"}
          </p>
          <p className="text-xs text-gray-300 mt-4 leading-relaxed">
            {emailDelivered ? (
              <>
                We have dispatched an email verification link to <strong className="text-white">{email}</strong>.
                Please verify your email address to activate your account and sign in.
              </>
            ) : (
              <>
                Your account was created, but we could not deliver the verification email to{" "}
                <strong className="text-white">{email}</strong>.
                {deliveryMessage ? (
                  <span className="block mt-2 text-amber-200/80 bg-amber-500/10 p-2 rounded-lg border border-amber-500/20 text-[11px]">
                    {deliveryMessage}
                  </span>
                ) : null}
                <span className="block mt-2 text-gray-400">
                  Please verify your mail server configuration or request a new verification email once mail service is available.
                </span>
              </>
            )}
          </p>
          <div className="mt-8 space-y-3">
            <Link
              href="/verify-email"
              className="w-full block py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-500 transition-colors shadow-md"
            >
              Enter Verification Token / Resend Email
            </Link>
            <Link
              href="/login"
              className="w-full block py-2 px-4 rounded-xl text-xs font-medium text-gray-400 hover:text-white transition-colors"
            >
              Return to Sign In
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-radial from-gray-900 via-gray-950 to-black">
      <div className="w-full max-w-md p-8 bg-gray-900/90 border border-gray-800 rounded-2xl shadow-2xl backdrop-blur-md">
        {/* Brand Header */}
        <div className="text-center mb-6">
          <div className="inline-flex w-12 h-12 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-600 to-cyan-500 items-center justify-center text-white font-bold text-xl shadow-lg shadow-indigo-500/30 mb-3">
            V
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-100">Create Account</h1>
          <p className="text-xs text-gray-400 mt-1">
            Enterprise AI Agent Governance & Risk Platform
          </p>
        </div>

        {/* Validating token loader */}
        {inviteValidating && (
          <div className="mb-5 p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 text-xs flex items-center gap-2">
            <div className="w-3.5 h-3.5 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin shrink-0" />
            <span>Validating organization invitation...</span>
          </div>
        )}

        {/* Invitation Valid Banner */}
        {inviteToken && inviteValid === true && (
          <div className="mb-5 p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-emerald-300 text-xs space-y-1">
            <div className="flex items-center gap-2 font-semibold text-emerald-200">
              <svg className="w-4 h-4 shrink-0 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span>Invitation Active</span>
            </div>
            <p className="text-[11px] text-emerald-300/90 pl-6">
              You are joining <strong className="text-white">{inviteOrgName}</strong> with role{" "}
              <span className="font-mono px-1 py-0.5 rounded bg-emerald-500/20 text-emerald-200 border border-emerald-500/30 text-[10px]">
                {inviteRole}
              </span>.
            </p>
          </div>
        )}

        {/* Invitation Invalid / Expired Banner */}
        {inviteToken && inviteValid === false && (
          <div className="mb-5 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/25 text-rose-300 text-xs space-y-2">
            <div className="flex items-center gap-2 font-semibold text-rose-200">
              <svg className="w-4 h-4 shrink-0 text-rose-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
              <span>Invitation Issue</span>
            </div>
            <p className="text-[11px] text-rose-300/90 pl-6">
              {inviteError || "This invitation link is invalid or has expired."}
            </p>
            <button
              type="button"
              onClick={() => {
                setInviteToken("");
                setInviteValid(null);
                setInviteError(null);
              }}
              className="mt-1 text-[11px] underline text-rose-200 hover:text-white pl-6 block"
            >
              Continue with standard individual registration
            </button>
          </div>
        )}

        {/* Individual Workspace Mode Banner */}
        {!inviteToken && (
          <div className="mb-5 p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 text-xs flex items-center gap-2">
            <svg className="w-4 h-4 shrink-0 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span>
              A dedicated personal workspace with <strong className="text-white">Administrator</strong> access will be created for you.
            </span>
          </div>
        )}

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs font-medium">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-gray-300 mb-1">
              Full Name / Display Name
            </label>
            <input
              type="text"
              required
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g. Jane Doe"
              className="w-full px-3.5 py-2.5 text-xs bg-gray-950/80 border border-gray-800 rounded-xl text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-300 mb-1">
              Work Email Address
              {inviteValid === true && (
                <span className="ml-2 text-[10px] text-emerald-400 font-normal">
                  (Locked to invitation)
                </span>
              )}
            </label>
            <input
              type="email"
              required
              disabled={inviteValid === true}
              readOnly={inviteValid === true}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="jane.doe@company.com"
              className={`w-full px-3.5 py-2.5 text-xs bg-gray-950/80 border border-gray-800 rounded-xl text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all ${
                inviteValid === true ? "opacity-75 cursor-not-allowed bg-gray-900 border-indigo-500/30" : ""
              }`}
            />
          </div>

          {(!inviteToken || inviteValid === false) && (
            <div>
              <label className="block text-xs font-semibold text-gray-300 mb-1">
                Workspace / Organization Name <span className="text-gray-500 font-normal">(optional)</span>
              </label>
              <input
                type="text"
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                placeholder={displayName.trim() ? `${displayName.trim()}'s Workspace` : "e.g. Acme Corp (optional)"}
                className="w-full px-3.5 py-2.5 text-xs bg-gray-950/80 border border-gray-800 rounded-xl text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-gray-300 mb-1">Password</label>
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="w-full px-3.5 py-2.5 pr-10 text-xs bg-gray-950/80 border border-gray-800 rounded-xl text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute inset-y-0 right-0 pr-3 flex items-center text-gray-400 hover:text-gray-200"
              >
                {showPassword ? <EyeOffIcon className="w-4 h-4" /> : <EyeIcon className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-300 mb-1">
              Confirm Password
            </label>
            <div className="relative">
              <input
                type={showConfirmPassword ? "text" : "password"}
                required
                value={passwordConfirm}
                onChange={(e) => setPasswordConfirm(e.target.value)}
                placeholder="••••••••••••"
                className="w-full px-3.5 py-2.5 pr-10 text-xs bg-gray-950/80 border border-gray-800 rounded-xl text-gray-100 placeholder-gray-500 focus:outline-hidden focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all"
              />
              <button
                type="button"
                onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                className="absolute inset-y-0 right-0 pr-3 flex items-center text-gray-400 hover:text-gray-200"
              >
                {showConfirmPassword ? <EyeOffIcon className="w-4 h-4" /> : <EyeIcon className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {/* Password Validation Checklist */}
          <div className="p-3 bg-gray-950/60 rounded-xl border border-gray-800/80 space-y-1.5 text-[11px]">
            <p className="font-semibold text-gray-400 mb-1">Security Standards:</p>
            <div className="grid grid-cols-2 gap-1 text-gray-400">
              <span className={hasMinLength ? "text-emerald-400 font-medium" : ""}>
                {hasMinLength ? "✓" : "○"} 8+ Characters
              </span>
              <span className={hasUppercase ? "text-emerald-400 font-medium" : ""}>
                {hasUppercase ? "✓" : "○"} Uppercase (A-Z)
              </span>
              <span className={hasLowercase ? "text-emerald-400 font-medium" : ""}>
                {hasLowercase ? "✓" : "○"} Lowercase (a-z)
              </span>
              <span className={hasNumber ? "text-emerald-400 font-medium" : ""}>
                {hasNumber ? "✓" : "○"} Number (0-9)
              </span>
              <span className={hasSpecial ? "text-emerald-400 font-medium" : ""}>
                {hasSpecial ? "✓" : "○"} Special Character
              </span>
              <span className={passwordsMatch ? "text-emerald-400 font-medium" : ""}>
                {passwordsMatch ? "✓" : "○"} Passwords Match
              </span>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || !isFormValid}
            className="w-full py-2.5 px-4 text-xs font-semibold rounded-xl bg-gradient-to-r from-indigo-500 to-purple-600 hover:from-indigo-400 hover:to-purple-500 text-white shadow-lg shadow-indigo-500/25 transition-all disabled:opacity-50 disabled:cursor-not-allowed focus:outline-hidden focus:ring-2 focus:ring-indigo-500"
          >
            {loading ? "Registering Account..." : "Create Account"}
          </button>
        </form>

        <div className="mt-6 text-center text-xs text-gray-400">
          Already registered?{" "}
          <Link href="/login" className="text-indigo-400 hover:text-indigo-300 font-medium">
            Sign In
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-gray-950 flex items-center justify-center">
          <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
        </div>
      }
    >
      <RegisterContent />
    </Suspense>
  );
}
