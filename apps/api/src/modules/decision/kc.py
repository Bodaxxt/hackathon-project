"""FAO-56 Crop Coefficient (Kc) stage resolution and climate adjustment."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from shared.exceptions import AppError

CropStage = Literal["ini", "dev", "mid", "late"]


class CropNotStartedError(AppError):
    """Raised when target_date is earlier than the crop planting_date."""

    def __init__(self, planting_date: date, target_date: date) -> None:
        super().__init__(
            message=(
                f"Target date {target_date.isoformat()} is before planting date "
                f"{planting_date.isoformat()}."
            ),
            code="crop_not_started",
            status_code=422,
        )


@dataclass(frozen=True)
class StageResult:
    """Resolved crop growth stage and Kc coefficient for a given date."""

    stage: CropStage
    kc: float
    days_since_plant: int


def adjust_kc_mid_climate(
    kc_mid: float,
    u2: float,
    rh_min_pct: float,
    max_height_m: float,
) -> float:
    """FAO-56 Eq. 62 / Chapter 7 Table 22 mid-season Kc climate adjustment.

    Applies ONLY to the mid-season stage:
        kc_mid_adj = kc_mid + (0.04 * (u2 - 2) - 0.004 * (RH_min - 45)) * (h / 3)^0.3
    """
    h = max(0.1, min(10.0, max_height_m))
    u2_clamped = max(1.0, min(6.0, u2))
    rh_clamped = max(20.0, min(80.0, rh_min_pct))
    return float(
        kc_mid + (0.04 * (u2_clamped - 2.0) - 0.004 * (rh_clamped - 45.0)) * ((h / 3.0) ** 0.3)
    )


def resolve_stage(
    planting_date: date,
    today: date,
    stage_lengths: dict[str, int],
    *,
    kc_ini: float,
    kc_mid: float,
    kc_end: float,
    u2: float | None = None,
    rh_min_pct: float | None = None,
    max_height_m: float = 1.0,
) -> StageResult:
    """Resolve FAO-56 crop growth stage and Kc (Table 11 / Figure 15).

    Stage lengths: {"ini": 30, "dev": 35, "mid": 40, "late": 25} in days.
    - If today < planting_date -> raise CropNotStartedError
    - If today beyond (ini + dev + mid + late) -> stage='late', kc = kc_end
    - 'ini' -> kc = kc_ini (constant)
    - 'dev' -> linear interpolation from kc_ini to kc_mid
    - 'mid' -> kc = kc_mid (adjusted per FAO-56 Eq. 62 if u2 & rh_min_pct given)
    - 'late' -> linear interpolation from kc_mid to kc_end
    """
    if today < planting_date:
        raise CropNotStartedError(planting_date=planting_date, target_date=today)

    days_since_plant = (today - planting_date).days
    l_ini = int(stage_lengths["ini"])
    l_dev = int(stage_lengths["dev"])
    l_mid = int(stage_lengths["mid"])
    l_late = int(stage_lengths["late"])

    effective_kc_mid = (
        adjust_kc_mid_climate(kc_mid, u2, rh_min_pct, max_height_m)
        if (u2 is not None and rh_min_pct is not None)
        else kc_mid
    )

    if days_since_plant < l_ini:
        return StageResult(
            stage="ini",
            kc=round(kc_ini, 3),
            days_since_plant=days_since_plant,
        )

    dev_end = l_ini + l_dev
    if days_since_plant < dev_end:
        fraction = (days_since_plant - l_ini) / l_dev if l_dev > 0 else 1.0
        kc_val = kc_ini + fraction * (effective_kc_mid - kc_ini)
        return StageResult(
            stage="dev",
            kc=round(kc_val, 3),
            days_since_plant=days_since_plant,
        )

    mid_end = dev_end + l_mid
    if days_since_plant < mid_end:
        return StageResult(
            stage="mid",
            kc=round(effective_kc_mid, 3),
            days_since_plant=days_since_plant,
        )

    late_end = mid_end + l_late
    if days_since_plant < late_end:
        fraction = (days_since_plant - mid_end) / l_late if l_late > 0 else 1.0
        kc_val = effective_kc_mid + fraction * (kc_end - effective_kc_mid)
        return StageResult(
            stage="late",
            kc=round(kc_val, 3),
            days_since_plant=days_since_plant,
        )

    # Harvest reached or exceeded
    return StageResult(
        stage="late",
        kc=round(kc_end, 3),
        days_since_plant=days_since_plant,
    )
