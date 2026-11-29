"use client";

/**
 * AppShell Layout Component for VERIDEX SecOps Dashboard (Phase 9.2).
 *
 * Provides the unified, dark-first application chrome:
 * - Desktop collapsible sidebar and mobile slide-out navigation drawer.
 * - Sticky top header with contextual page title and user profile.
 * - Scrollable main content viewport with responsive padding.
 */

import React, { useState } from "react";
import { useAuth } from "@/components/auth/auth-context";
import { Sidebar } from "./sidebar";
import { Header } from "./header";

interface AppShellProps {
  children: React.ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const { user, isLoading } = useAuth();
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState(false);

  // Guard against unhydrated authentication: wait for auth and authorization
  // context to be established before rendering protected navigation chrome and content.
  if (isLoading || !user) {
    return (
      <div
        data-testid="app-shell-loading"
        className="flex h-screen w-full items-center justify-center bg-gray-950 text-gray-100"
      >
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-indigo-500 via-purple-600 to-cyan-500 flex items-center justify-center text-white font-bold text-xl shadow-lg shadow-indigo-500/30 animate-pulse">
            V
          </div>
          <div className="flex flex-col items-center gap-2">
            <span className="text-xs font-mono uppercase tracking-widest text-gray-400">
              Establishing VERIDEX Security Context
            </span>
            <div className="w-40 h-1 bg-gray-800 rounded-full overflow-hidden">
              <div className="w-full h-full bg-indigo-500 animate-pulse" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen w-full overflow-hidden bg-gray-950 text-gray-100">
      {/* Navigation Sidebar */}
      <Sidebar
        isMobileOpen={isMobileOpen}
        onMobileClose={() => setIsMobileOpen(false)}
        isCollapsed={isCollapsed}
        onToggleCollapse={() => setIsCollapsed((prev) => !prev)}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden">
        <Header onOpenMobileNav={() => setIsMobileOpen(true)} />
        <main
          className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 focus:outline-hidden"
          id="main-content"
          tabIndex={-1}
        >
          <div className="max-w-7xl mx-auto space-y-6">{children}</div>
        </main>
      </div>
    </div>
  );
}

