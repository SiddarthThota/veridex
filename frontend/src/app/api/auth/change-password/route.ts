/**
 * BFF Route Handler: POST /api/auth/change-password
 *
 * Proxies authenticated password change request to FastAPI backend.
 * Clears current session cookie since backend revokes all active sessions upon password change.
 */

import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { getFastApiBaseUrl } from "@/lib/bff-client";
import { validateCsrf } from "@/lib/csrf";
import { decryptSession, SESSION_COOKIE_NAME } from "@/lib/session";

export async function POST(request: Request) {
  const csrfResult = validateCsrf(request);
  if (!csrfResult.valid) {
    return NextResponse.json(
      { error: `CSRF validation failed: ${csrfResult.reason}` },
      { status: 403 }
    );
  }

  const cookieStore = await cookies();
  const sessionCookie = cookieStore.get(SESSION_COOKIE_NAME);

  if (!sessionCookie?.value) {
    return NextResponse.json(
      { error: "Authentication required" },
      { status: 401 }
    );
  }

  const session = await decryptSession(sessionCookie.value);
  if (!session?.access_token) {
    cookieStore.delete(SESSION_COOKIE_NAME);
    return NextResponse.json(
      { error: "Invalid or expired session" },
      { status: 401 }
    );
  }

  let body: {
    current_password?: string;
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

  const { current_password, new_password, new_password_confirm } = body;
  if (!current_password || !new_password || !new_password_confirm) {
    return NextResponse.json(
      { error: "Current password and new password confirmation are required" },
      { status: 400 }
    );
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const response = await fetch(`${baseUrl}/api/v1/auth/change-password`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${session.access_token}`,
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        current_password,
        new_password,
        new_password_confirm,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      return NextResponse.json(
        { error: data.detail || "Failed to update password" },
        { status: response.status }
      );
    }

    // Since sessions are revoked on backend upon password change, delete local session cookie
    cookieStore.delete(SESSION_COOKIE_NAME);

    return NextResponse.json(
      { success: true, message: data.message || "Password updated successfully. Please log in again." },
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
