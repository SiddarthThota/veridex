/**
 * BFF Route Handler: POST /api/auth/logout
 *
 * Terminates user session by notifying backend to blacklist the active
 * JWT in Redis, and deleting the encrypted veridex_session cookie.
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

  if (sessionCookie?.value) {
    try {
      const session = await decryptSession(sessionCookie.value);
      if (session?.access_token) {
        const baseUrl = getFastApiBaseUrl();
        await fetch(`${baseUrl}/api/v1/auth/logout`, {
          method: "POST",
          headers: {
            Authorization: `Bearer ${session.access_token}`,
            Accept: "application/json",
          },
        }).catch(() => {
          // Non-fatal if backend is unreachable; cookie is still purged
        });
      }
    } catch {
      // Non-fatal decryption failure
    }
  }

  cookieStore.delete(SESSION_COOKIE_NAME);

  return NextResponse.json({ success: true, message: "Logged out successfully" });
}
