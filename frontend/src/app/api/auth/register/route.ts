/**
 * BFF Route Handler: POST /api/auth/register
 *
 * Validates public registration requests, proxies to backend /api/v1/auth/register,
 * enforcing VIEWER role and organization onboarding.
 */

import { NextResponse } from "next/server";
import { getFastApiBaseUrl } from "@/lib/bff-client";
import { validateCsrf } from "@/lib/csrf";

export async function POST(request: Request) {
  // 1. Validate CSRF
  const csrfResult = validateCsrf(request);
  if (!csrfResult.valid) {
    return NextResponse.json(
      { error: `CSRF validation failed: ${csrfResult.reason}` },
      { status: 403 }
    );
  }

  // 2. Parse request body
  let body: {
    email?: string;
    display_name?: string;
    password?: string;
    password_confirm?: string;
    organization_name?: string;
    invitation_token?: string;
  };

  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: "Invalid JSON request body" },
      { status: 400 }
    );
  }

  const { email, display_name, password, password_confirm, organization_name, invitation_token } = body;

  if (!email || !display_name || !password || !password_confirm) {
    return NextResponse.json(
      { error: "All required registration fields must be provided" },
      { status: 400 }
    );
  }

  if (password !== password_confirm) {
    return NextResponse.json(
      { error: "Passwords do not match" },
      { status: 400 }
    );
  }

  // 3. Proxy to FastAPI backend
  const baseUrl = getFastApiBaseUrl();
  try {
    const response = await fetch(`${baseUrl}/api/v1/auth/register`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        email,
        display_name,
        password,
        password_confirm,
        organization_name: organization_name || null,
        invitation_token: invitation_token || null,
      }),
    });

    const data = await response.json();

    if (!response.ok) {
      return NextResponse.json(
        { error: data.detail || "Registration failed" },
        { status: response.status }
      );
    }

    return NextResponse.json(
      {
        success: true,
        user: data,
        email_delivered: data.email_delivered ?? true,
        message: data.email_delivery_message || "Account created successfully",
      },
      { status: 201 }
    );
  } catch (err) {
    const errorMsg = err instanceof Error ? err.message : "Internal server error";
    return NextResponse.json(
      { error: `Backend connection failure: ${errorMsg}` },
      { status: 502 }
    );
  }
}
