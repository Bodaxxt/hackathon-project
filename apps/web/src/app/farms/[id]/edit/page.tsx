"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import React, { useEffect, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { Farm, SoilType } from "@/types/farm";

export default function EditFarmPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const t = useTranslations("farms");
  const tCommon = useTranslations("common");
  const accessToken = useAuthStore((state) => state.accessToken);

  const [name, setName] = useState("");
  const [soilType, setSoilType] = useState<SoilType | "">("");
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    apiClient
      .get<Farm>(`/api/v1/farms/${params.id}`)
      .then((res) => {
        setName(res.data.name);
        setSoilType(res.data.soil_type ?? "");
        setNotes(res.data.notes ?? "");
      })
      .catch(() => router.replace("/farms"))
      .finally(() => setLoading(false));
  }, [accessToken, params.id, router]);

  if (!accessToken) {
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiClient.patch(`/api/v1/farms/${params.id}`, {
        name: name.trim(),
        soil_type: soilType || null,
        notes: notes.trim() || null,
      });
      router.push(`/farms/${params.id}`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell>
      {loading ? (
        <p className="text-sm text-muted">{tCommon("loading")}</p>
      ) : (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <h1 className="font-display text-2xl font-semibold text-soil">
              {t("editTitle")}
            </h1>
            <Button
              asChild
              variant="outline"
              className="border-soil/40 text-soil"
            >
              <Link href={`/farms/${params.id}`}>{tCommon("back")}</Link>
            </Button>
          </div>

          <Card className="border-muted/20 bg-cream shadow-subtle">
            <CardHeader>
              <CardTitle className="text-lg text-soil">{name}</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="space-y-2">
                  <label
                    htmlFor="edit-name"
                    className="block text-sm font-medium text-ink"
                  >
                    {t("nameLabel")}
                  </label>
                  <input
                    id="edit-name"
                    type="text"
                    required
                    minLength={2}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink focus:border-soil focus:outline-none"
                  />
                </div>

                <div className="space-y-2">
                  <label
                    htmlFor="edit-soil"
                    className="block text-sm font-medium text-ink"
                  >
                    {t("soilLabel")}
                  </label>
                  <select
                    id="edit-soil"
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
                    htmlFor="edit-notes"
                    className="block text-sm font-medium text-ink"
                  >
                    {t("notesLabel")}
                  </label>
                  <input
                    id="edit-notes"
                    type="text"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="h-11 w-full rounded-md border border-muted/30 bg-cream px-3 text-base text-ink focus:border-soil focus:outline-none"
                  />
                </div>

                <Button
                  type="submit"
                  disabled={saving}
                  className="h-12 w-full bg-soil text-base text-cream hover:bg-soil/90"
                >
                  {t("saveChanges")}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
