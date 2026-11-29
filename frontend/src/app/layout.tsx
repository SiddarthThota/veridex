import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { cookies } from "next/headers";
import "./globals.css";
import { AuthProvider } from "@/components/auth/auth-context";
import { decryptSession, SESSION_COOKIE_NAME } from "@/lib/session";
import type { User, Organization } from "@/types/auth";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Veridex — AI Agent Governance Platform",
  description:
    "Govern AI Agents Before They Act. Enterprise-grade governance, security, audit, and observability for AI agents.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  let initialUser: User | null = null;
  let initialOrganization: Organization | null = null;

  try {
    const cookieStore = await cookies();
    const sessionCookie = cookieStore.get(SESSION_COOKIE_NAME);
    if (sessionCookie?.value) {
      const session = await decryptSession(sessionCookie.value);
      if (session?.user) {
        initialUser = session.user;
        if (session.user.organization_id) {
          initialOrganization = {
            id: session.user.organization_id,
            name: session.user.organization_name || "Veridex Enterprise Tenant",
            slug: "veridex-enterprise",
            status: "active",
          };
        }
      }
    }
  } catch {
    // Fall back to client-side identity resolution if cookie is unreadable
  }

  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col bg-gray-950 text-gray-100 font-sans">
        <AuthProvider initialUser={initialUser} initialOrganization={initialOrganization}>
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
