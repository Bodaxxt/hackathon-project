"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { useAuthStore } from "@/stores/authStore";

export default function HomePage() {
  const router = useRouter();
  const t = useTranslations("common");
  const accessToken = useAuthStore((state) => state.accessToken);

  useEffect(() => {
    if (accessToken) {
      router.replace("/dashboard");
    } else {
      router.replace("/login");
    }
  }, [accessToken, router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-cream px-4 text-sm text-muted">
      {t("loading")}
    </main>
  );
}
