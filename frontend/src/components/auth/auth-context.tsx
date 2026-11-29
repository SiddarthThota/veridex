"use client";

/**
 * Authentication and Organization Context for VERIDEX (Phase 9.2).
 *
 * Provides reactive access to current user identity, role, and organization
 * across client components. Supports immediate client-side login hydration,
 * automatic session restoration, and server-side initial state hydration.
 */

import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from "react";
import { usePathname, useRouter } from "next/navigation";
import type { User, Organization } from "@/types/auth";
import { PUBLIC_PATHS } from "@/lib/permissions";

interface AuthContextValue {
  user: User | null;
  organization: Organization | null;
  isLoading: boolean;
  login: (user: User, organization?: Organization | null) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

interface AuthProviderProps {
  children: React.ReactNode;
  initialUser?: User | null;
  initialOrganization?: Organization | null;
}

export function AuthProvider({
  children,
  initialUser = null,
  initialOrganization = null,
}: AuthProviderProps) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(initialUser);
  const [organization, setOrganization] = useState<Organization | null>(initialOrganization);
  const [isLoading, setIsLoading] = useState(!initialUser);

  // Sync with initialUser if updated from server layout props
  useEffect(() => {
    if (initialUser) {
      setUser(initialUser);
      setIsLoading(false);
    }
  }, [initialUser]);

  useEffect(() => {
    if (initialOrganization) {
      setOrganization(initialOrganization);
    }
  }, [initialOrganization]);

  const fetchIdentity = useCallback(async () => {
    try {
      // 1. Fetch authenticated user profile through BFF
      const meRes = await fetch("/api/auth/me", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });

      if (!meRes.ok) {
        setUser(null);
        setOrganization(null);
        setIsLoading(false);
        return;
      }

      const meData = await meRes.json();
      const currentUser: User | null = meData.user || null;
      setUser(currentUser);

      // 2. Fetch user's organization profile through BFF reverse proxy
      if (currentUser?.organization_id) {
        const orgRes = await fetch("/api/bff/organizations/my", {
          headers: { Accept: "application/json" },
          cache: "no-store",
        });

        if (orgRes.ok) {
          const orgData = await orgRes.json();
          setOrganization(orgData);
        } else if (currentUser.organization_name) {
          setOrganization({
            id: currentUser.organization_id,
            name: currentUser.organization_name,
            slug: "veridex-enterprise",
            status: "active",
          });
        }
      }
    } catch {
      setUser(null);
      setOrganization(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Login handler: immediately populates client auth context before route navigation
  const login = useCallback(
    async (newUser: User, newOrg?: Organization | null) => {
      setUser(newUser);
      setIsLoading(false);

      if (newOrg !== undefined) {
        setOrganization(newOrg);
      } else if (newUser.organization_id) {
        setOrganization({
          id: newUser.organization_id,
          name: newUser.organization_name || "Veridex Enterprise Tenant",
          slug: "veridex-enterprise",
          status: "active",
        });
      }

      // Concurrently fetch full organization profile from BFF
      try {
        const orgRes = await fetch("/api/bff/organizations/my", {
          headers: { Accept: "application/json" },
          cache: "no-store",
        });
        if (orgRes.ok) {
          const orgData = await orgRes.json();
          setOrganization(orgData);
        }
      } catch {
        // Non-fatal
      }
    },
    []
  );

  // Probe identity on mount and whenever route changes into a protected path if user is null
  const hasMountedRef = useRef(false);
  useEffect(() => {
    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      if (!initialUser) {
        fetchIdentity();
      }
      return;
    }

    // On subsequent route navigations: if on protected route and user is missing, fetch identity
    if (!user && pathname && !PUBLIC_PATHS.has(pathname)) {
      setIsLoading(true);
      fetchIdentity();
    }
  }, [pathname, user, initialUser, fetchIdentity]);

  const logout = useCallback(async () => {
    setIsLoading(true);
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Veridex-Request": "1",
        },
      });
    } finally {
      setUser(null);
      setOrganization(null);
      setIsLoading(false);
      router.push("/login");
    }
  }, [router]);

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        isLoading,
        login,
        logout,
        refresh: fetchIdentity,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
