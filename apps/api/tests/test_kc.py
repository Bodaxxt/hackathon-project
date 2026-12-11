from datetime import date, timedelta

import pytest

from modules.decision.kc import CropNotStartedError, adjust_kc_mid_climate, resolve_stage

STAGES = {"ini": 30, "dev": 40, "mid": 45, "late": 30}


def test_kc_stage_boundaries_and_interpolation() -> None:
    """Stage resolution matches FAO-56 boundaries and linear interpolation."""
    plant = date(2026, 10, 1)

    # Initial stage: day 0 and day 29
    s0 = resolve_stage(plant, plant, STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80)
    assert s0.stage == "ini"
    assert s0.kc == 0.60
    assert s0.days_since_plant == 0

    s29 = resolve_stage(
        plant, plant + timedelta(days=29), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
    )
    assert s29.stage == "ini"
    assert s29.kc == 0.60

    # Development stage: day 30 (start) and day 50 (midpoint of 40d dev -> 0.60 + 0.5*0.55 = 0.875)
    s30 = resolve_stage(
        plant, plant + timedelta(days=30), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
    )
    assert s30.stage == "dev"
    assert s30.kc == 0.60

    s50 = resolve_stage(
        plant, plant + timedelta(days=50), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
    )
    assert s50.stage == "dev"
    assert s50.kc == 0.875

    # Mid stage: day 70
    s70 = resolve_stage(
        plant, plant + timedelta(days=70), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
    )
    assert s70.stage == "mid"
    assert s70.kc == 1.15

    # Late stage: day 130 (midpoint of 30d late -> 1.15 + 0.5*(0.80-1.15) = 0.975)
    s130 = resolve_stage(
        plant, plant + timedelta(days=130), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
    )
    assert s130.stage == "late"
    assert s130.kc == 0.975

    # Past harvest: day 160 -> stage='late', kc=kc_end
    s160 = resolve_stage(
        plant, plant + timedelta(days=160), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
    )
    assert s160.stage == "late"
    assert s160.kc == 0.80


def test_kc_mid_climate_adjustment_only_in_mid_stage() -> None:
    """FAO-56 Eq. 62 wind/humidity adjustment applies to mid-season but not ini."""
    plant = date(2026, 10, 1)
    adj_mid = adjust_kc_mid_climate(1.15, u2=4.0, rh_min_pct=25.0, max_height_m=1.5)
    assert adj_mid > 1.15

    ini = resolve_stage(
        plant,
        plant + timedelta(days=10),
        STAGES,
        kc_ini=0.60,
        kc_mid=1.15,
        kc_end=0.80,
        u2=4.0,
        rh_min_pct=25.0,
        max_height_m=1.5,
    )
    assert ini.kc == 0.60

    mid = resolve_stage(
        plant,
        plant + timedelta(days=80),
        STAGES,
        kc_ini=0.60,
        kc_mid=1.15,
        kc_end=0.80,
        u2=4.0,
        rh_min_pct=25.0,
        max_height_m=1.5,
    )
    assert mid.kc == round(adj_mid, 3)


def test_kc_crop_not_started_raises() -> None:
    """today < planting_date raises CropNotStartedError."""
    plant = date(2026, 10, 15)
    with pytest.raises(CropNotStartedError):
        resolve_stage(
            plant, plant - timedelta(days=1), STAGES, kc_ini=0.60, kc_mid=1.15, kc_end=0.80
        )
