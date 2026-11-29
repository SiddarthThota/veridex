/**
 * BFF Route Handler: POST /api/auth/resend-verification
 *
 * Proxies resend verification request to FastAPI backend.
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

  let body: { email?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: "Invalid JSON request body" },
      { status: 400 }
    );
  }

  const { email } = body;
  if (!email || typeof email !== "string" || !email.trim()) {
    return NextResponse.json(
      { error: "Email address is required" },
      { status: 400 }
    );
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const res = await fetch(`${baseUrl}/api/v1/auth/resend-verification`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ email: email.trim() }),
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      return NextResponse.json(
        { error: data.detail || data.message || "Failed to resend verification email" },
        { status: res.status }
      );
    }

    return NextResponse.json({
      message: data.message || "If an unverified account exists, verification instructions have been dispatched.",
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Service error";
    return NextResponse.json(
      { error: `Backend unavailable: ${message}` },
      { status: 503 }
    );
  }
}
