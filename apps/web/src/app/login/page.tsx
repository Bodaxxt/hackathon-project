"use client";

import { Sprout } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import React, { useState } from "react";

import { LanguageToggle } from "@/components/LanguageToggle";
import { PhoneInput } from "@/components/PhoneInput";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { apiClient } from "@/lib/api";

export default function LoginPage() {
  const t = useTranslations("auth");
  const tCommon = useTranslations("common");
  const router = useRouter();

  const [phone, setPhone] = useState("+20");
  const [purpose, setPurpose] = useState<"login" | "register">("login");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (phone.length < 10) {
      setError(t("invalidPhone"));
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.post<{
        message: string;
        expires_in: number;
        dev_otp?: string | null;
      }>("/api/v1/auth/request-otp", {
        phone,
        purpose,
      });

      const params = new URLSearchParams({
        phone,
        purpose,
      });
      if (res.data.dev_otp) {
        params.set("dev_otp", res.data.dev_otp);
      }
      router.push(`/verify?${params.toString()}`);
    } catch {
      setError(t("invalidPhone"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-cream px-4 py-6">
      <div className="mx-auto flex max-w-md items-center justify-between">
        <div className="flex items-center gap-2 font-display text-lg font-semibold text-soil">
          <Sprout className="h-5 w-5 text-olive" strokeWidth={1.75} />
          <span>{tCommon("appName")}</span>
        </div>
        <LanguageToggle />
      </div>

      <main className="mx-auto mt-10 max-w-md">
        <Card className="border-muted/20 bg-cream shadow-subtle">
          <CardHeader>
            <CardTitle className="text-2xl text-soil">
              {t("loginTitle")}
            </CardTitle>
            <CardDescription className="text-muted">
              {t("loginSubtitle")}
            </CardDescription>
          </CardHeader>

          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="grid grid-cols-2 gap-2 rounded-md border border-muted/20 p-1">
                <button
                  type="button"
                  onClick={() => setPurpose("login")}
                  className={
                    purpose === "login"
                      ? "rounded-sm bg-soil py-2 text-sm font-medium text-cream"
                      : "rounded-sm py-2 text-sm font-medium text-muted hover:text-ink"
                  }
                >
                  {t("purposeLogin")}
                </button>
                <button
                  type="button"
                  onClick={() => setPurpose("register")}
                  className={
                    purpose === "register"
                      ? "rounded-sm bg-soil py-2 text-sm font-medium text-cream"
                      : "rounded-sm py-2 text-sm font-medium text-muted hover:text-ink"
                  }
                >
                  {t("purposeRegister")}
                </button>
              </div>

              <div className="space-y-2">
                <label
                  htmlFor="phone-input"
                  className="block text-sm font-medium text-ink"
                >
                  {t("phoneLabel")}
                </label>
                <PhoneInput
                  id="phone-input"
                  value={phone}
                  onChange={setPhone}
                  placeholder={t("phonePlaceholder")}
                  disabled={loading}
                />
              </div>

              {error ? (
                <p className="rounded-sm border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
                  {error}
                </p>
              ) : null}

              <Button
                type="submit"
                disabled={loading}
                className="h-12 w-full bg-soil text-base text-cream hover:bg-soil/90"
              >
                {loading ? t("sendingOtp") : t("sendOtp")}
              </Button>
            </form>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
