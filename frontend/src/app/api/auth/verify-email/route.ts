/**
 * BFF Route Handler: POST /api/auth/verify-email
 *
 * Proxies email verification token to FastAPI backend.
 */

import { NextResponse } from "next/server";
import { getFastApiBaseUrl } from "@/lib/bff-client";
import { validateCsrf } from "@/lib/csrf";

export async function POST(request: Request) {
  const csrfResult = validateCsrf(request);
  if (!csrfResult.valid) {
    return NextResponse.json(
      { error: `CSRF validation failed: ${csrfResult.reason}` },
      { status: 403 }
    );
  }

  let body: { token?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: "Invalid JSON request body" },
      { status: 400 }
    );
  }

  const { token } = body;
  if (!token || typeof token !== "string" || !token.trim()) {
    return NextResponse.json(
      { error: "Verification token is required" },
      { status: 400 }
    );
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const res = await fetch(`${baseUrl}/api/v1/auth/verify-email`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ token: token.trim() }),
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      return NextResponse.json(
        { error: data.detail || data.message || "Failed to verify email address" },
        { status: res.status }
      );
    }

    return NextResponse.json({
      message: data.message || "Email address verified successfully.",
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Service error";
    return NextResponse.json(
      { error: `Backend unavailable: ${message}` },
      { status: 503 }
    );
  }
}
