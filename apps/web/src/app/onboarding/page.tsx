"use client";

import { Sprout } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import React, { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { type Locale, useAppLocale } from "@/lib/i18n";
import { type AuthUser, useAuthStore } from "@/stores/authStore";

export default function OnboardingPage() {
  const t = useTranslations("auth");
  const tCommon = useTranslations("common");
  const router = useRouter();
  const { locale, setLocale } = useAppLocale();
  const { accessToken, user, setUser } = useAuthStore();

  const [name, setName] = useState(user?.name ?? "");
  const [selectedLang, setSelectedLang] = useState<Locale>(locale);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
    }
  }, [accessToken, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      setLocale(selectedLang);
      const res = await apiClient.patch<AuthUser>("/api/v1/auth/me", {
        name: name.trim(),
        language: selectedLang,
      });
      setUser(res.data);
      router.replace("/dashboard");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-cream px-4 py-8">
      <div className="mx-auto flex max-w-md items-center gap-2 font-display text-lg font-semibold text-soil">
        <Sprout className="h-5 w-5 text-olive" strokeWidth={1.75} />
        <span>{tCommon("appName")}</span>
      </div>

      <main className="mx-auto mt-8 max-w-md">
        <Card className="border-muted/20 bg-cream shadow-subtle">
          <CardHeader>
            <CardTitle className="text-2xl text-soil">
              {t("onboardingTitle")}
            </CardTitle>
            <CardDescription className="text-muted">
              {t("onboardingSubtitle")}
            </CardDescription>
          </CardHeader>

          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="space-y-2">
                <label
                  htmlFor="onboarding-name"
                  className="block text-sm font-medium text-ink"
                >
                  {t("nameLabel")}
                </label>
                <input
                  id="onboarding-name"
                  type="text"
                  required
                  minLength={2}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t("namePlaceholder")}
                  className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink placeholder:text-muted/70 focus:border-soil focus:outline-none"
                />
              </div>

              <div className="space-y-2">
                <span className="block text-sm font-medium text-ink">
                  {t("languageLabel")}
                </span>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedLang("ar")}
                    className={
                      selectedLang === "ar"
                        ? "rounded-md border border-soil bg-soil py-2.5 text-sm font-medium text-cream"
                        : "rounded-md border border-soil/40 bg-cream py-2.5 text-sm font-medium text-soil"
                    }
                  >
                    {t("arabicOption")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelectedLang("en")}
                    className={
                      selectedLang === "en"
                        ? "rounded-md border border-soil bg-soil py-2.5 text-sm font-medium text-cream"
                        : "rounded-md border border-soil/40 bg-cream py-2.5 text-sm font-medium text-soil"
                    }
                  >
                    {t("englishOption")}
                  </button>
                </div>
              </div>

              <Button
                type="submit"
                disabled={loading || name.trim().length < 2}
                className="h-12 w-full bg-soil text-base text-cream hover:bg-soil/90"
              >
                {t("continueButton")}
              </Button>
            </form>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
