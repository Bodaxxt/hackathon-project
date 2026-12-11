"use client";

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LocateFixed, RotateCcw, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import React, { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { GeoJsonPolygon } from "@/types/farm";

interface MapPickerProps {
  value: GeoJsonPolygon | null;
  onChange?: (polygon: GeoJsonPolygon | null) => void;
  readOnly?: boolean;
  initialCenter?: [number, number];
}

const DEFAULT_CENTER: [number, number] = [30.0444, 31.2357]; // Cairo / Nile Delta gateway
const EARTH_RADIUS_M = 6371008.8;

/** Compute spherical polygon area in hectares from [lat, lng] vertices. */
export function computeAreaHectares(points: Array<[number, number]>): number {
  if (points.length < 3) {
    return 0;
  }
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  let total = 0;
  for (let i = 0; i < points.length; i += 1) {
    const p1 = points[i]!;
    const p2 = points[(i + 1) % points.length]!;
    const lat1 = toRad(p1[0]);
    const lon1 = toRad(p1[1]);
    const lat2 = toRad(p2[0]);
    const lon2 = toRad(p2[1]);
    total += (lon2 - lon1) * (2 + Math.sin(lat1) + Math.sin(lat2));
  }
  const areaSqM = Math.abs((total * EARTH_RADIUS_M * EARTH_RADIUS_M) / 2);
  return Number((areaSqM / 10000).toFixed(4));
}

function toGeoJsonPolygon(
  points: Array<[number, number]>,
): GeoJsonPolygon | null {
  if (points.length < 3) {
    return null;
  }
  const ring = points.map(([lat, lng]) => [lng, lat]);
  const first = ring[0]!;
  ring.push([first[0]!, first[1]!]);
  return {
    type: "Polygon",
    coordinates: [ring],
  };
}

function fromGeoJsonPolygon(
  poly: GeoJsonPolygon | null,
): Array<[number, number]> {
  const ring = poly?.coordinates?.[0];
  if (!ring || ring.length < 4) {
    return [];
  }
  return ring.slice(0, -1).map(([lng, lat]) => [lat ?? 0, lng ?? 0]);
}

export function MapPicker({
  value,
  onChange,
  readOnly = false,
  initialCenter,
}: MapPickerProps) {
  const t = useTranslations("farms");
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const [points, setPoints] = useState<Array<[number, number]>>(() =>
    fromGeoJsonPolygon(value),
  );

  const liveAreaHa = useMemo(() => computeAreaHectares(points), [points]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) {
      return;
    }

    const startCenter: [number, number] =
      points[0] ?? initialCenter ?? DEFAULT_CENTER;

    const map = L.map(containerRef.current, {
      center: startCenter,
      zoom: points.length > 0 ? 15 : 12,
      attributionControl: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    if (!readOnly) {
      map.on("click", (ev: L.LeafletMouseEvent) => {
        setPoints((prev) => {
          const next: Array<[number, number]> = [
            ...prev,
            [ev.latlng.lat, ev.latlng.lng],
          ];
          onChange?.(toGeoJsonPolygon(next));
          return next;
        });
      });
    }

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [readOnly]);

  useEffect(() => {
    const group = layerGroupRef.current;
    const map = mapRef.current;
    if (!group || !map) {
      return;
    }

    group.clearLayers();

    points.forEach(([lat, lng]) => {
      L.circleMarker([lat, lng], {
        radius: 6,
        color: "#5C4033",
        weight: 2,
        fillColor: "#5C4033",
        fillOpacity: 1,
      }).addTo(group);
    });

    if (points.length >= 2) {
      if (points.length >= 3) {
        const polygon = L.polygon(points, {
          color: "#5C4033",
          weight: 2.5,
          fillColor: "#6B7F3A",
          fillOpacity: 0.25,
        }).addTo(group);
        if (readOnly) {
          map.fitBounds(polygon.getBounds(), { padding: [24, 24] });
        }
      } else {
        L.polyline(points, {
          color: "#5C4033",
          weight: 2,
          dashArray: "4 4",
        }).addTo(group);
      }
    }
  }, [points, readOnly]);

  const handleUseMyLocation = () => {
    if (!navigator.geolocation || !mapRef.current) {
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        mapRef.current?.setView(
          [pos.coords.latitude, pos.coords.longitude],
          16,
        );
      },
      () => {
        // Ignore geolocation denial gracefully
      },
    );
  };

  const handleUndo = () => {
    setPoints((prev) => {
      const next = prev.slice(0, -1);
      onChange?.(toGeoJsonPolygon(next));
      return next;
    });
  };

  const handleClear = () => {
    setPoints([]);
    onChange?.(null);
  };

  return (
    <div className="space-y-3">
      {!readOnly ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleUseMyLocation}
              className="gap-1.5 border-soil/40 bg-cream text-soil"
            >
              <LocateFixed className="h-4 w-4" strokeWidth={1.75} />
              <span>{t("useMyLocation")}</span>
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleUndo}
              disabled={points.length === 0}
              className="gap-1.5 border-soil/40 bg-cream text-soil"
            >
              <RotateCcw className="h-4 w-4" strokeWidth={1.75} />
              <span>{t("undoPoint")}</span>
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleClear}
              disabled={points.length === 0}
              className="gap-1.5 border-danger/40 bg-cream text-danger"
            >
              <Trash2 className="h-4 w-4" strokeWidth={1.75} />
              <span>{t("clearPolygon")}</span>
            </Button>
          </div>

          <span
            data-testid="map-live-area"
            className="rounded-sm border border-olive/30 bg-olive/10 px-2.5 py-1 text-xs font-medium text-olive"
          >
            {t("liveArea", { area: liveAreaHa.toFixed(2) })}
          </span>
        </div>
      ) : null}

      <div
        ref={containerRef}
        data-testid="farm-map"
        className="h-72 w-full rounded-md border border-muted/30 bg-wheat/10 sm:h-80"
      />
    </div>
  );
}
