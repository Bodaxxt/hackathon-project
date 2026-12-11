"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { AdvisoryCard } from "@/components/AdvisoryCard";
import { AppShell } from "@/components/AppShell";
import { EmptyState } from "@/components/EmptyState";
import { WeatherStrip } from "@/components/WeatherStrip";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { useAppLocale } from "@/lib/i18n";
import { useAuthStore } from "@/stores/authStore";
import type { Farm } from "@/types/farm";

const MapPicker = dynamic(
  () => import("@/components/MapPicker").then((mod) => mod.MapPicker),
  { ssr: false },
);

export default function FarmDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const t = useTranslations("farms");
  const tCommon = useTranslations("common");
  const { locale } = useAppLocale();
  const accessToken = useAuthStore((state) => state.accessToken);

  const [farm, setFarm] = useState<Farm | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    apiClient
      .get<Farm>(`/api/v1/farms/${params.id}`)
      .then((res) => setFarm(res.data))
      .catch(() => router.replace("/farms"))
      .finally(() => setLoading(false));
  }, [accessToken, params.id, router]);

  if (!accessToken) {
    return null;
  }

  return (
    <AppShell>
      {loading || !farm ? (
        <p className="text-sm text-muted">{tCommon("loading")}</p>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="font-display text-2xl font-semibold text-soil">
              {farm.name}
            </h1>
            <div className="flex items-center gap-2">
              <Button
                asChild
                variant="outline"
                className="border-soil/40 text-soil"
              >
                <Link href={`/farms/${farm.id}/edit`}>{tCommon("edit")}</Link>
              </Button>
              <Button
                asChild
                variant="outline"
                className="border-soil/40 text-soil"
              >
                <Link href="/farms">{tCommon("back")}</Link>
              </Button>
            </div>
          </div>

          <Card className="border-muted/20 bg-cream shadow-subtle">
            <CardContent className="grid gap-4 pt-6 sm:grid-cols-3">
              <div>
                <p className="text-xs text-muted">{t("detailArea")}</p>
                <p className="mt-1 font-semibold text-ink">
                  {farm.area_ha.toFixed(2)} {tCommon("hectareUnit")}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted">{t("detailSoil")}</p>
                <p className="mt-1 font-semibold text-ink">
                  {farm.soil_type
                    ? t(
                        `soil${farm.soil_type.charAt(0).toUpperCase()}${farm.soil_type.slice(1)}` as
                          "soilSandy" | "soilClay" | "soilLoam" | "soilSilt",
                      )
                    : t("soilNone")}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted">{t("detailNotes")}</p>
                <p className="mt-1 text-sm text-ink">{farm.notes ?? "—"}</p>
              </div>
            </CardContent>
          </Card>

          <MapPicker value={farm.geom_geojson} readOnly />

          <AdvisoryCard farmId={farm.id} />

          <WeatherStrip farmId={farm.id} />

          <Card className="border-muted/20 bg-cream shadow-subtle">
            <CardHeader>
              <CardTitle className="text-lg text-soil">
                {t("cropsSectionTitle")}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {farm.crops.length === 0 ? (
                <EmptyState
                  illustration="sprout"
                  title={t("cropsSectionTitle")}
                  description={t("cropsPlaceholder")}
                />
              ) : (
                <div className="flex flex-wrap gap-2">
                  {farm.crops.map((fc) => (
                    <span
                      key={fc.id}
                      className="rounded-sm border border-olive/30 bg-olive/10 px-3 py-1 text-sm font-medium text-olive"
                    >
                      {locale === "ar" ? fc.crop.name_ar : fc.crop.name_en} (
                      {fc.planting_date})
                    </span>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
