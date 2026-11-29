/**
 * BFF Route Handler: PATCH /api/auth/profile
 *
 * Updates profile attributes (display_name) for the authenticated user session.
 */

import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { getFastApiBaseUrl } from "@/lib/bff-client";
import { validateCsrf } from "@/lib/csrf";
import { decryptSession, encryptSession, getSessionCookieOptions, SESSION_COOKIE_NAME } from "@/lib/session";
import type { SessionData, User } from "@/types/auth";

export async function PATCH(request: Request) {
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
    return NextResponse.json({ error: "Not authenticated" }, { status: 401 });
  }

  const session = await decryptSession(sessionCookie.value);
  if (!session || !session.access_token) {
    return NextResponse.json({ error: "Session expired" }, { status: 401 });
  }

  let body: { display_name?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON request body" }, { status: 400 });
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const res = await fetch(`${baseUrl}/api/v1/auth/me`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.access_token}`,
        Accept: "application/json",
      },
      body: JSON.stringify(body),
    });

    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return NextResponse.json(
        { error: data.detail || "Failed to update profile" },
        { status: res.status }
      );
    }

    const updatedUser: User = data;

    // Reseal updated user into session cookie
    const updatedSession: SessionData = {
      ...session,
      user: updatedUser,
    };
    const encryptedCookie = await encryptSession(updatedSession);
    const cookieOptions = getSessionCookieOptions();

    const response = NextResponse.json({
      user: updatedUser,
      message: "Profile updated successfully",
    });

    response.cookies.set(SESSION_COOKIE_NAME, encryptedCookie, cookieOptions);
    return response;
  } catch (err) {
    const message = err instanceof Error ? err.message : "Service error";
    return NextResponse.json(
      { error: `Backend unavailable: ${message}` },
      { status: 503 }
    );
  }
}
