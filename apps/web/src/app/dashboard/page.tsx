"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { FarmListResponse } from "@/types/farm";

export default function DashboardPage() {
  const t = useTranslations("dashboard");
  const router = useRouter();
  const { accessToken, user } = useAuthStore();
  const [farmCount, setFarmCount] = useState<number | null>(null);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    apiClient
      .get<FarmListResponse>("/api/v1/farms?page=1&page_size=1")
      .then((res) => {
        if (!cancelled) {
          setFarmCount(res.data.total);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setFarmCount(0);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [accessToken, router]);

  if (!accessToken) {
    return null;
  }

  const displayName = user?.name?.trim() || t("farmerFallback");

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="font-display text-2xl font-semibold text-soil">
          {t("welcome", { name: displayName })}
        </h1>

        {farmCount === 0 || farmCount === null ? (
          <EmptyState
            illustration="watering-can"
            title={t("noFarmsTitle")}
            description={t("noFarmsBody")}
            action={
              <Button asChild className="bg-soil text-cream hover:bg-soil/90">
                <Link href="/farms/new" className="gap-2">
                  <Plus className="h-4 w-4" strokeWidth={1.75} />
                  <span>{t("addFirstFarm")}</span>
                </Link>
              </Button>
            }
          />
        ) : (
          <Card className="border-muted/20 bg-cream shadow-subtle">
            <CardHeader>
              <CardTitle className="text-lg text-soil">
                {t("farmsSummary", { count: farmCount })}
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-3">
              <Button asChild className="bg-soil text-cream hover:bg-soil/90">
                <Link href="/farms">{t("viewFarms")}</Link>
              </Button>
              <Button
                asChild
                variant="outline"
                className="border-soil/40 bg-cream text-soil"
              >
                <Link href="/farms/new" className="gap-1.5">
                  <Plus className="h-4 w-4" strokeWidth={1.75} />
                  <span>{t("addFirstFarm")}</span>
                </Link>
              </Button>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
