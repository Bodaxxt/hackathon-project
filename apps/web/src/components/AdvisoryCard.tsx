"use client";

import { Clock, HelpCircle, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api";
import { useAppLocale } from "@/lib/i18n";

interface AdvisoryData {
  id: string;
  farm_id: string;
  advisory_date: string;
  et0_mm: number;
  kc: number;
  etc_mm: number;
  effective_rain_mm: number;
  net_irrigation_mm: number;
  water_liters: number;
  action: "irrigate" | "postpone" | "reduce" | "skip";
  time_window: "early_morning" | "evening" | "anytime" | null;
  reason_ar: string;
  reason_en: string;
  override_applied: string | null;
}

interface AdvisoryExplainData {
  advisory_id: string;
  et0_mm: number;
  kc: number;
  crop_stage: string | null;
  days_since_plant: number | null;
  etc_mm: number;
  effective_rain_mm: number;
  net_irrigation_mm: number;
  water_liters: number;
  override_applied: string | null;
  engine_version: string;
}

const ACTION_BADGE_STYLES: Record<AdvisoryData["action"], string> = {
  irrigate: "border-olive/40 bg-olive/15 text-olive",
  postpone: "border-sky bg-sky/25 text-ink",
  reduce: "border-wheat bg-wheat/25 text-soil",
  skip: "border-muted/40 bg-muted/15 text-muted",
};

export function AdvisoryCard({ farmId }: { farmId: string }) {
  const t = useTranslations("advisory");
  const { locale } = useAppLocale();

  const [advisory, setAdvisory] = useState<AdvisoryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [hasError, setHasError] = useState(false);

  const [explainOpen, setExplainOpen] = useState(false);
  const [explainData, setExplainData] = useState<AdvisoryExplainData | null>(
    null,
  );
  const [explainLoading, setExplainLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setHasError(false);

    apiClient
      .get<AdvisoryData>(`/api/v1/farms/${farmId}/advisory/today`)
      .then((res) => {
        if (!cancelled) {
          setAdvisory(res.data);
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

  const handleOpenExplain = async () => {
    if (!advisory) {
      return;
    }
    setExplainOpen(true);
    if (explainData) {
      return;
    }
    setExplainLoading(true);
    try {
      const res = await apiClient.get<AdvisoryExplainData>(
        `/api/v1/advisories/${advisory.id}/explain`,
      );
      setExplainData(res.data);
    } finally {
      setExplainLoading(false);
    }
  };

  const actionLabel = (action: AdvisoryData["action"]) => {
    if (action === "irrigate") return t("actionIrrigate");
    if (action === "postpone") return t("actionPostpone");
    if (action === "reduce") return t("actionReduce");
    return t("actionSkip");
  };

  const timeWindowLabel = (tw: AdvisoryData["time_window"]) => {
    if (tw === "early_morning") return t("windowEarlyMorning");
    if (tw === "evening") return t("windowEvening");
    if (tw === "anytime") return t("windowAnytime");
    return null;
  };

  return (
    <>
      <section
        aria-label={t("title")}
        className="rounded-lg border border-soil bg-cream p-5"
      >
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-display text-lg font-semibold text-soil">
            {t("title")}
          </h2>

          {advisory ? (
            <span
              className={`rounded-sm border px-2.5 py-0.5 text-xs font-semibold ${ACTION_BADGE_STYLES[advisory.action]}`}
            >
              {actionLabel(advisory.action)}
            </span>
          ) : null}
        </div>

        {loading ? (
          <p className="mt-4 animate-pulse text-sm text-muted">
            {t("loading")}
          </p>
        ) : hasError || !advisory ? (
          <p className="mt-4 text-sm text-danger">{t("error")}</p>
        ) : (
          <div className="mt-4 space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <div className="flex items-baseline gap-2">
                <span
                  data-testid="advisory-liters"
                  className="font-display text-5xl font-bold leading-none text-soil"
                >
                  {advisory.water_liters.toLocaleString(
                    locale === "ar" ? "ar-EG" : "en-US",
                  )}
                </span>
                <span className="text-base font-medium text-muted">
                  {t("litersUnit")}
                </span>
              </div>

              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleOpenExplain}
                className="gap-1.5 border-soil bg-cream text-soil hover:bg-wheat/15"
              >
                <HelpCircle className="h-4 w-4" strokeWidth={1.75} />
                <span>{t("whyButton")}</span>
              </Button>
            </div>

            {timeWindowLabel(advisory.time_window) ? (
              <div className="inline-flex items-center gap-1.5 rounded-sm border border-muted/30 bg-wheat/15 px-2.5 py-1 text-xs font-medium text-ink">
                <Clock className="h-3.5 w-3.5 text-soil" strokeWidth={1.75} />
                <span>{timeWindowLabel(advisory.time_window)}</span>
              </div>
            ) : null}

            <p className="text-sm text-ink">
              {locale === "ar" ? advisory.reason_ar : advisory.reason_en}
            </p>
          </div>
        )}
      </section>

      {explainOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t("explainTitle")}
          className="fixed inset-0 z-50 flex justify-end bg-ink/40"
        >
          <div className="h-full w-full max-w-sm overflow-y-auto border-s border-soil bg-cream p-5">
            <div className="flex items-center justify-between border-b border-muted/20 pb-3">
              <h3 className="font-display text-lg font-semibold text-soil">
                {t("explainTitle")}
              </h3>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setExplainOpen(false)}
                aria-label={t("close")}
                className="border-soil/40 text-soil"
              >
                <X className="h-4 w-4" strokeWidth={1.75} />
              </Button>
            </div>

            {explainLoading || !explainData ? (
              <p className="mt-4 text-sm text-muted">{t("loading")}</p>
            ) : (
              <dl className="mt-4 space-y-3 text-sm">
                <div className="flex justify-between border-b border-muted/15 pb-2">
                  <dt className="text-muted">{t("et0Label")}</dt>
                  <dd className="font-semibold text-ink">
                    {explainData.et0_mm.toFixed(2)} mm
                  </dd>
                </div>
                <div className="flex justify-between border-b border-muted/15 pb-2">
                  <dt className="text-muted">{t("kcLabel")}</dt>
                  <dd className="font-semibold text-ink">
                    {explainData.kc.toFixed(2)}
                    {explainData.crop_stage
                      ? ` (${explainData.crop_stage})`
                      : ""}
                  </dd>
                </div>
                <div className="flex justify-between border-b border-muted/15 pb-2">
                  <dt className="text-muted">{t("etcLabel")}</dt>
                  <dd className="font-semibold text-ink">
                    {explainData.etc_mm.toFixed(2)} mm
                  </dd>
                </div>
                <div className="flex justify-between border-b border-muted/15 pb-2">
                  <dt className="text-muted">{t("rainLabel")}</dt>
                  <dd className="font-semibold text-ink">
                    {explainData.effective_rain_mm.toFixed(2)} mm
                  </dd>
                </div>
                <div className="flex justify-between border-b border-muted/15 pb-2">
                  <dt className="text-muted">{t("netLabel")}</dt>
                  <dd className="font-semibold text-soil">
                    {explainData.net_irrigation_mm.toFixed(2)} mm
                  </dd>
                </div>
                <div className="flex justify-between pb-2">
                  <dt className="text-muted">{t("overrideLabel")}</dt>
                  <dd className="font-semibold text-ink">
                    {explainData.override_applied ?? t("noOverride")}
                  </dd>
                </div>
              </dl>
            )}
          </div>
        </div>
      ) : null}
    </>
  );
}
