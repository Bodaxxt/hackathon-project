"use client";

import { Cloud, CloudRain, Sun } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { apiClient } from "@/lib/api";
import { useAppLocale } from "@/lib/i18n";

interface WeatherDayItem {
  forecast_date: string;
  temp_max_c: number | null;
  temp_min_c: number | null;
  precip_prob_pct: number | null;
  precip_mm: number | null;
}

interface FarmWeatherResponse {
  farm_id: string;
  grid_key: string;
  cached: boolean;
  days: WeatherDayItem[];
}

function WeatherIcon({
  precipProb,
  precipMm,
}: {
  precipProb: number | null;
  precipMm: number | null;
}) {
  if ((precipMm ?? 0) >= 0.5 || (precipProb ?? 0) >= 50) {
    return <CloudRain className="h-5 w-5 text-sky" strokeWidth={1.75} />;
  }
  if ((precipProb ?? 0) >= 20) {
    return <Cloud className="h-5 w-5 text-muted" strokeWidth={1.75} />;
  }
  return <Sun className="h-5 w-5 text-wheat" strokeWidth={1.75} />;
}

function RainDots({ prob }: { prob: number | null }) {
  const filled = prob === null ? 0 : Math.min(3, Math.round((prob / 100) * 3));
  return (
    <div
      className="flex items-center justify-center gap-1"
      aria-label={`${prob ?? 0}%`}
    >
      {[0, 1, 2].map((idx) => (
        <span
          key={idx}
          className={
            idx < filled
              ? "h-1.5 w-1.5 rounded-full bg-soil"
              : "h-1.5 w-1.5 rounded-full border border-muted/40 bg-transparent"
          }
        />
      ))}
    </div>
  );
}

export function WeatherStrip({ farmId }: { farmId: string }) {
  const t = useTranslations("weather");
  const { locale } = useAppLocale();
  const [days, setDays] = useState<WeatherDayItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setHasError(false);

    apiClient
      .get<FarmWeatherResponse>(`/api/v1/farms/${farmId}/weather`)
      .then((res) => {
        if (!cancelled) {
          setDays(res.data.days);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHasError(true);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [farmId]);

  const formatDayName = (isoDate: string) => {
    const dt = new Date(`${isoDate}T12:00:00Z`);
    return new Intl.DateTimeFormat(locale === "ar" ? "ar-EG" : "en-US", {
      weekday: "short",
    }).format(dt);
  };

  return (
    <section aria-label={t("title")} className="space-y-3">
      <h2 className="font-display text-lg font-semibold text-soil">
        {t("title")}
      </h2>

      {loading ? (
        <div className="flex gap-2.5 overflow-x-auto pb-1">
          {Array.from({ length: 7 }).map((_, idx) => (
            <div
              key={idx}
              className="h-28 min-w-[84px] flex-1 animate-pulse rounded-md border border-soil/20 bg-wheat/10"
            />
          ))}
        </div>
      ) : hasError ? (
        <div className="rounded-md border border-danger/30 bg-cream px-4 py-3 text-sm text-danger">
          {t("error")}
        </div>
      ) : days.length === 0 ? (
        <div className="rounded-md border border-soil/25 bg-cream px-4 py-3 text-sm text-muted">
          {t("empty")}
        </div>
      ) : (
        <div
          dir={locale === "ar" ? "rtl" : "ltr"}
          className="flex gap-2.5 overflow-x-auto pb-1"
        >
          {days.map((day) => (
            <div
              key={day.forecast_date}
              className="flex min-w-[84px] flex-1 flex-col items-center justify-between gap-2 rounded-md border border-soil/30 bg-cream px-2.5 py-3 text-center"
            >
              <span className="text-xs font-medium text-ink">
                {formatDayName(day.forecast_date)}
              </span>

              <WeatherIcon
                precipProb={day.precip_prob_pct}
                precipMm={day.precip_mm}
              />

              <div className="flex items-baseline gap-1 font-display text-sm">
                <span className="font-semibold text-soil">
                  {day.temp_max_c !== null
                    ? `${Math.round(day.temp_max_c)}°`
                    : "—"}
                </span>
                <span className="text-xs text-muted">
                  {day.temp_min_c !== null
                    ? `${Math.round(day.temp_min_c)}°`
                    : ""}
                </span>
              </div>

              <RainDots prob={day.precip_prob_pct} />
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
