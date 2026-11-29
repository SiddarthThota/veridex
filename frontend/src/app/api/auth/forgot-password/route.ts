/**
 * BFF Route Handler: POST /api/auth/forgot-password
 *
 * Proxies password recovery request to FastAPI backend.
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

  if (!body.email) {
    return NextResponse.json(
      { error: "Email address is required" },
      { status: 400 }
    );
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const response = await fetch(`${baseUrl}/api/v1/auth/forgot-password`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ email: body.email }),
    });

    const data = await response.json();
    return NextResponse.json(
      { success: true, message: data.message || "Instructions sent" },
      { status: response.status }
    );
  } catch (err) {
    const errorMsg = err instanceof Error ? err.message : "Internal server error";
    return NextResponse.json(
      { error: `Backend connection failure: ${errorMsg}` },
      { status: 502 }
    );
  }
}
