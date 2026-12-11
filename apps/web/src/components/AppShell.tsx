"use client";

import { LogOut, Sprout } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import React from "react";

import { LanguageToggle } from "@/components/LanguageToggle";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

export function AppShell({ children }: { children: React.ReactNode }) {
  const t = useTranslations("common");
  const pathname = usePathname();
  const router = useRouter();
  const { clearAuth } = useAuthStore();

  const handleLogout = async () => {
    try {
      await apiClient.post("/api/v1/auth/logout");
    } catch {
      // Proceed with local logout even if token already expired
    } finally {
      clearAuth();
      router.replace("/login");
    }
  };

  return (
    <div className="min-h-screen bg-cream text-ink">
      <header className="border-b border-muted/20 bg-cream">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-4">
            <Link
              href="/dashboard"
              className="flex items-center gap-2 font-display text-lg font-semibold text-soil"
            >
              <Sprout className="h-5 w-5 text-olive" strokeWidth={1.75} />
              <span>{t("appName")}</span>
            </Link>

            <nav className="flex items-center gap-3 text-sm">
              <Link
                href="/dashboard"
                className={
                  pathname === "/dashboard"
                    ? "font-semibold text-soil"
                    : "text-muted hover:text-ink"
                }
              >
                {t("navDashboard")}
              </Link>
              <Link
                href="/farms"
                className={
                  pathname.startsWith("/farms")
                    ? "font-semibold text-soil"
                    : "text-muted hover:text-ink"
                }
              >
                {t("navFarms")}
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2">
            <LanguageToggle />
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleLogout}
              className="gap-1.5 border-soil/40 bg-cream text-soil hover:bg-wheat/15"
            >
              <LogOut className="h-4 w-4" strokeWidth={1.75} />
              <span className="hidden sm:inline">{t("logout")}</span>
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
}
