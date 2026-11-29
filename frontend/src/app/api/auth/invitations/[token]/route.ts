import { NextResponse } from "next/server";
import { getFastApiBaseUrl } from "@/lib/bff-client";

interface RouteContext {
  params: Promise<{ token: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  const { token } = await context.params;

  if (!token || typeof token !== "string" || token.trim().length === 0) {
    return NextResponse.json(
      { valid: false, reason: "Missing invitation token" },
      { status: 400 }
    );
  }

  const baseUrl = getFastApiBaseUrl();
  try {
    const res = await fetch(`${baseUrl}/api/v1/auth/invitations/${encodeURIComponent(token.trim())}`, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
    });

    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch (err) {
    const errorMsg = err instanceof Error ? err.message : "Internal server error";
    return NextResponse.json(
      { valid: false, reason: `Verification service unavailable: ${errorMsg}` },
      { status: 502 }
    );
  }
}
