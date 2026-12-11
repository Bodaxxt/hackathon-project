"use client";

import { MapPin, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAppLocale } from "@/lib/i18n";
import type { Farm } from "@/types/farm";

interface FarmCardProps {
  farm: Farm;
  onDelete: (id: string) => void;
}

export function FarmCard({ farm, onDelete }: FarmCardProps) {
  const tCommon = useTranslations("common");
  const tFarms = useTranslations("farms");
  const { locale } = useAppLocale();

  const soilLabel = farm.soil_type
    ? tFarms(
        `soil${farm.soil_type.charAt(0).toUpperCase()}${farm.soil_type.slice(1)}` as
          "soilSandy" | "soilClay" | "soilLoam" | "soilSilt",
      )
    : tFarms("soilNone");

  return (
    <Card className="border-muted/20 bg-cream shadow-subtle">
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-3">
        <div className="min-w-0">
          <Link href={`/farms/${farm.id}`} className="hover:underline">
            <CardTitle className="truncate text-lg text-soil">
              {farm.name}
            </CardTitle>
          </Link>
          <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
            <MapPin
              className="h-4 w-4 shrink-0 text-olive"
              strokeWidth={1.75}
            />
            <span>
              {farm.area_ha.toFixed(2)} {tCommon("hectareUnit")} · {soilLabel}
            </span>
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <Button
            variant="outline"
            size="sm"
            asChild
            className="border-soil/40 text-soil"
          >
            <Link href={`/farms/${farm.id}/edit`} aria-label={tCommon("edit")}>
              <Pencil className="h-4 w-4" strokeWidth={1.75} />
            </Link>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onDelete(farm.id)}
            aria-label={tCommon("delete")}
            className="border-danger/40 text-danger hover:bg-danger/10"
          >
            <Trash2 className="h-4 w-4" strokeWidth={1.75} />
          </Button>
        </div>
      </CardHeader>

      {farm.crops.length > 0 ? (
        <CardContent className="flex flex-wrap gap-2 pt-0">
          {farm.crops.map((fc) => (
            <span
              key={fc.id}
              className="rounded-sm border border-olive/30 bg-olive/10 px-2.5 py-0.5 text-xs font-medium text-olive"
            >
              {locale === "ar" ? fc.crop.name_ar : fc.crop.name_en}
            </span>
          ))}
        </CardContent>
      ) : null}
    </Card>
  );
}
