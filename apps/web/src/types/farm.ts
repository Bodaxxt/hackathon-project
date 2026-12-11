export interface GeoJsonPolygon {
  type: "Polygon";
  coordinates: number[][][];
}

export interface GeoJsonPoint {
  type: "Point";
  coordinates: number[];
}

export type SoilType = "sandy" | "clay" | "loam" | "silt";

export interface Crop {
  id: string;
  name_ar: string;
  name_en: string;
  kc_ini: string;
  kc_mid: string;
  kc_end: string;
  stage_lengths: Record<string, number>;
  is_active: boolean;
}

export interface FarmCrop {
  id: string;
  farm_id: string;
  crop_id: string;
  planting_date: string;
  harvest_date: string | null;
  is_active: boolean;
  crop: Crop;
}

export interface Farm {
  id: string;
  user_id: string;
  name: string;
  geom_geojson: GeoJsonPolygon;
  centroid_geojson: GeoJsonPoint;
  area_ha: number;
  soil_type: SoilType | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  crops: FarmCrop[];
}

export interface FarmListResponse {
  items: Farm[];
  total: number;
  page: number;
  page_size: number;
}
