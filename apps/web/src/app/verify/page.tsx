"use client";

import { ArrowRight, Sprout } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import React, { Suspense, useEffect, useState } from "react";

import { LanguageToggle } from "@/components/LanguageToggle";
import { OtpInput } from "@/components/OtpInput";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { type AuthUser, useAuthStore } from "@/stores/authStore";

function VerifyContent() {
  const t = useTranslations("auth");
  const tCommon = useTranslations("common");
  const router = useRouter();
  const searchParams = useSearchParams();
  const setAuth = useAuthStore((state) => state.setAuth);

  const phone = searchParams.get("phone") ?? "";
  const purpose = (
    searchParams.get("purpose") === "register" ? "register" : "login"
  ) as "login" | "register";
  const initialDevOtp = searchParams.get("dev_otp");

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(initialDevOtp);
  const [secondsLeft, setSecondsLeft] = useState(60);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!phone) {
      router.replace("/login");
    }
  }, [phone, router]);

  useEffect(() => {
    if (secondsLeft <= 0) {
      return;
    }
    const timer = setInterval(() => {
      setSecondsLeft((prev) => Math.max(prev - 1, 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [secondsLeft]);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (code.length !== 6) {
      setError(t("invalidOtp"));
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.post<{
        access_token: string;
        refresh_token: string;
        user: AuthUser;
      }>("/api/v1/auth/verify-otp", {
        phone,
        code,
        purpose,
        name:
          purpose === "register"
            ? name.trim() || t("onboardingTitle")
            : undefined,
      });

      setAuth(res.data.access_token, res.data.user);

      if (purpose === "register" || !res.data.user.name) {
        router.replace("/onboarding");
      } else {
        router.replace("/dashboard");
      }
    } catch {
      setError(t("invalidOtp"));
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    if (secondsLeft > 0 || !phone) {
      return;
    }
    setError(null);
    try {
      const res = await apiClient.post<{ dev_otp?: string | null }>(
        "/api/v1/auth/request-otp",
        { phone, purpose },
      );
      if (res.data.dev_otp) {
        setDevOtp(res.data.dev_otp);
      }
      setSecondsLeft(60);
    } catch {
      setError(tCommon("errorGeneric"));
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
              {t("verifyTitle")}
            </CardTitle>
            <CardDescription className="text-muted">
              {t("verifySubtitle", { phone })}
            </CardDescription>
          </CardHeader>

          <CardContent>
            <form onSubmit={handleVerify} className="space-y-5">
              {purpose === "register" ? (
                <div className="space-y-2">
                  <label
                    htmlFor="register-name"
                    className="block text-sm font-medium text-ink"
                  >
                    {t("nameLabel")}
                  </label>
                  <input
                    id="register-name"
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder={t("namePlaceholder")}
                    className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink placeholder:text-muted/70 focus:border-soil focus:outline-none"
                  />
                </div>
              ) : null}

              <OtpInput value={code} onChange={setCode} disabled={loading} />

              {devOtp ? (
                <p
                  data-testid="dev-otp-hint"
                  className="rounded-sm border border-olive/30 bg-olive/10 px-3 py-2 text-center text-xs font-medium text-olive"
                >
                  {t("devOtpHint", { code: devOtp })}
                </p>
              ) : null}

              {error ? (
                <p className="rounded-sm border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
                  {error}
                </p>
              ) : null}

              <Button
                type="submit"
                disabled={loading || code.length !== 6}
                className="h-12 w-full bg-soil text-base text-cream hover:bg-soil/90"
              >
                {loading ? t("verifying") : t("verifyButton")}
              </Button>

              <div className="flex items-center justify-between text-sm">
                <Link
                  href="/login"
                  className="inline-flex items-center gap-1 text-muted hover:text-ink"
                >
                  <ArrowRight className="h-4 w-4" strokeWidth={1.75} />
                  <span>{tCommon("back")}</span>
                </Link>

                <button
                  type="button"
                  onClick={handleResend}
                  disabled={secondsLeft > 0}
                  className="font-medium text-soil disabled:text-muted"
                >
                  {secondsLeft > 0
                    ? t("resendIn", { seconds: secondsLeft })
                    : t("resendNow")}
                </button>
              </div>
            </form>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-cream" />}>
      <VerifyContent />
    </Suspense>
  );
}
