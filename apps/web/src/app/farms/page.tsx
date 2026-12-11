"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { EmptyState } from "@/components/EmptyState";
import { FarmCard } from "@/components/FarmCard";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { Farm, FarmListResponse } from "@/types/farm";

export default function FarmsListPage() {
  const t = useTranslations("farms");
  const tCommon = useTranslations("common");
  const router = useRouter();
  const accessToken = useAuthStore((state) => state.accessToken);

  const [farms, setFarms] = useState<Farm[]>([]);
  const [loading, setLoading] = useState(true);

  const loadFarms = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<FarmListResponse>("/api/v1/farms");
      setFarms(res.data.items);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    void loadFarms();
  }, [accessToken, loadFarms, router]);

  const handleDelete = async (id: string) => {
    if (!window.confirm(t("deleteConfirm"))) {
      return;
    }
    await apiClient.delete(`/api/v1/farms/${id}`);
    setFarms((prev) => prev.filter((item) => item.id !== id));
  };

  if (!accessToken) {
    return null;
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-display text-2xl font-semibold text-soil">
            {t("listTitle")}
          </h1>
          <Button asChild className="bg-soil text-cream hover:bg-soil/90">
            <Link href="/farms/new" className="gap-1.5">
              <Plus className="h-4 w-4" strokeWidth={1.75} />
              <span>{t("addFarm")}</span>
            </Link>
          </Button>
        </div>

        {loading ? (
          <p className="text-sm text-muted">{tCommon("loading")}</p>
        ) : farms.length === 0 ? (
          <EmptyState
            illustration="field"
            title={t("emptyTitle")}
            description={t("emptyBody")}
            action={
              <Button asChild className="bg-soil text-cream hover:bg-soil/90">
                <Link href="/farms/new" className="gap-1.5">
                  <Plus className="h-4 w-4" strokeWidth={1.75} />
                  <span>{t("addFarm")}</span>
                </Link>
              </Button>
            }
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {farms.map((farm) => (
              <FarmCard key={farm.id} farm={farm} onDelete={handleDelete} />
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
