from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class FarmLocation:
    """Farm identifier and WGS84 centroid coordinates for grid grouping."""

    farm_id: UUID
    lat: float
    lon: float


def grid_key(lat: float, lon: float, resolution: float = 0.05) -> str:
    """Compute a ~5km grid cell key for deduplicating weather API calls."""
    return f"{round(lat / resolution)}_{round(lon / resolution)}"


def group_farms_by_grid(
    farms: list[FarmLocation],
    resolution: float = 0.05,
) -> dict[str, list[FarmLocation]]:
    """Group farms into grid cells so each cell shares a single upstream API call."""
    grouped: dict[str, list[FarmLocation]] = defaultdict(list)
    for farm in farms:
        grouped[grid_key(farm.lat, farm.lon, resolution=resolution)].append(farm)
    return dict(grouped)
