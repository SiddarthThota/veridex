/**
 * BFF Route Handler: POST /api/auth/reset-password
 *
 * Proxies password reset confirmation with token to FastAPI backend.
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

  let body: {
    token?: string;
    new_password?: string;
    new_password_confirm?: string;
  };

  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: "Invalid JSON request body" },
      { status: 400 }
    );
  }

  const { token, new_password, new_password_confirm } = body;
  if (!token || !new_password || !new_password_confirm) {
    return NextResponse.json(
      { error: "Reset token and new password confirmation are required" },
      { status: 400 }
    );
  }

  if (new_password !== new_password_confirm) {
    return NextResponse.json(
      { error: "Passwords do not match" },
      { status: 400 }
    );
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const response = await fetch(`${baseUrl}/api/v1/auth/reset-password`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        token,
        new_password,
        new_password_confirm,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      return NextResponse.json(
        { error: data.detail || "Password reset failed" },
        { status: response.status }
      );
    }

    return NextResponse.json(
      { success: true, message: data.message || "Password updated successfully" },
      { status: 200 }
    );
  } catch (err) {
    const errorMsg = err instanceof Error ? err.message : "Internal server error";
    return NextResponse.json(
      { error: `Backend connection failure: ${errorMsg}` },
      { status: 502 }
    );
  }
}
