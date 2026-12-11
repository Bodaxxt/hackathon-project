"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import React, { useEffect, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { GeoJsonPolygon, SoilType } from "@/types/farm";

const MapPicker = dynamic(
  () => import("@/components/MapPicker").then((mod) => mod.MapPicker),
  { ssr: false },
);

export default function NewFarmPage() {
  const t = useTranslations("farms");
  const tCommon = useTranslations("common");
  const router = useRouter();
  const accessToken = useAuthStore((state) => state.accessToken);

  const [name, setName] = useState("");
  const [soilType, setSoilType] = useState<SoilType | "">("");
  const [notes, setNotes] = useState("");
  const [polygon, setPolygon] = useState<GeoJsonPolygon | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
    }
  }, [accessToken, router]);

  if (!accessToken) {
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!polygon) {
      setError(t("polygonRequired"));
      return;
    }

    setLoading(true);
    try {
      await apiClient.post("/api/v1/farms", {
        name: name.trim(),
        geom_geojson: polygon,
        soil_type: soilType || null,
        notes: notes.trim() || null,
      });
      router.push("/farms");
    } catch {
      setError(tCommon("errorGeneric"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="font-display text-2xl font-semibold text-soil">
            {t("addFarm")}
          </h1>
          <Button
            asChild
            variant="outline"
            className="border-soil/40 text-soil"
          >
            <Link href="/farms">{tCommon("back")}</Link>
          </Button>
        </div>

        <Card className="border-muted/20 bg-cream shadow-subtle">
          <CardHeader>
            <CardTitle className="text-lg text-soil">{t("mapLabel")}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="space-y-2">
                <label
                  htmlFor="farm-name"
                  className="block text-sm font-medium text-ink"
                >
                  {t("nameLabel")}
                </label>
                <input
                  id="farm-name"
                  type="text"
                  required
                  minLength={2}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t("namePlaceholder")}
                  className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink placeholder:text-muted/70 focus:border-soil focus:outline-none"
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <label
                    htmlFor="farm-soil"
                    className="block text-sm font-medium text-ink"
                  >
                    {t("soilLabel")}
                  </label>
                  <select
                    id="farm-soil"
                    value={soilType}
                    onChange={(e) =>
                      setSoilType(e.target.value as SoilType | "")
                    }
                    className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink focus:border-soil focus:outline-none"
                  >
                    <option value="">{t("soilNone")}</option>
                    <option value="sandy">{t("soilSandy")}</option>
                    <option value="clay">{t("soilClay")}</option>
                    <option value="loam">{t("soilLoam")}</option>
                    <option value="silt">{t("soilSilt")}</option>
                  </select>
                </div>

                <div className="space-y-2">
                  <label
                    htmlFor="farm-notes"
                    className="block text-sm font-medium text-ink"
                  >
                    {t("notesLabel")}
                  </label>
                  <input
                    id="farm-notes"
                    type="text"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder={t("notesPlaceholder")}
                    className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink placeholder:text-muted/70 focus:border-soil focus:outline-none"
                  />
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-xs text-muted">{t("mapHint")}</p>
                <MapPicker value={polygon} onChange={setPolygon} />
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
                {loading ? t("creating") : t("createSubmit")}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
