"use client";

import { Languages } from "lucide-react";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { useAppLocale } from "@/lib/i18n";
import { useAuthStore } from "@/stores/authStore";

export function LanguageToggle() {
  const t = useTranslations("common");
  const { locale, setLocale } = useAppLocale();
  const { accessToken, user, setUser } = useAuthStore();

  const handleToggle = async () => {
    const next = locale === "ar" ? "en" : "ar";
    setLocale(next);

    if (accessToken && user) {
      try {
        const res = await apiClient.patch("/api/v1/auth/me", {
          language: next,
        });
        setUser(res.data);
      } catch {
        // Keep local cookie preference even if network fails on 3G
      }
    }
  };

  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={handleToggle}
      data-testid="language-toggle"
      className="gap-1.5 border-soil/40 bg-cream text-soil hover:bg-wheat/15"
    >
      <Languages className="h-4 w-4" strokeWidth={1.75} />
      <span>{t("languageToggle")}</span>
    </Button>
  );
}
