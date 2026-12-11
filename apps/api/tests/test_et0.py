import json
from pathlib import Path

import pytest

from modules.decision.et0 import InvalidWeatherError, compute, compute_et0_breakdown

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "fao56_reference_cases.json"


def test_fao56_reference_cases_within_tolerance() -> None:
    """All 6 FAO-56 reference cases match within +-0.05 mm/day."""
    cases = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert len(cases) >= 6

    for case in cases:
        result = compute(
            t_max_c=case["t_max_c"],
            t_min_c=case["t_min_c"],
            rh_mean_pct=case["rh_mean_pct"],
            wind_speed_ms=case["wind_speed_ms"],
            solar_rad_mj=case["solar_rad_mj"],
            latitude_deg=case["latitude_deg"],
            elevation_m=case["elevation_m"],
            day_of_year=case["day_of_year"],
        )
        assert abs(result - case["expected_et0_mm"]) <= 0.05, case["name"]


def test_cairo_summer_and_winter_sanity() -> None:
    """Cairo July ET0 is ~6-8 mm/day and Cairo January ET0 is ~2-3 mm/day."""
    july = compute(
        t_max_c=35.0,
        t_min_c=22.0,
        rh_mean_pct=52.0,
        wind_speed_ms=2.8,
        solar_rad_mj=27.5,
        latitude_deg=30.04,
        elevation_m=25.0,
        day_of_year=196,
    )
    jan = compute(
        t_max_c=19.0,
        t_min_c=9.0,
        rh_mean_pct=62.0,
        wind_speed_ms=2.2,
        solar_rad_mj=12.5,
        latitude_deg=30.04,
        elevation_m=25.0,
        day_of_year=15,
    )
    assert 6.0 <= july <= 8.0
    assert 2.0 <= jan <= 3.0


def test_et0_negative_rn_clamped_to_zero() -> None:
    """When net radiation is negative and wind/VPD is zero, ET0 clamps to 0.0."""
    bd = compute_et0_breakdown(
        t_max_c=5.0,
        t_min_c=-5.0,
        rh_mean_pct=100.0,
        wind_speed_ms=0.0,
        solar_rad_mj=0.5,
        latitude_deg=65.0,
        elevation_m=100.0,
        day_of_year=355,
    )
    assert bd.rn < 0.0
    assert bd.et0_mm == 0.0


def test_et0_missing_or_invalid_inputs_raise() -> None:
    """None inputs or physically invalid bounds raise InvalidWeatherError."""
    with pytest.raises(InvalidWeatherError):
        compute(
            t_max_c=None,
            t_min_c=10.0,
            rh_mean_pct=50.0,
            wind_speed_ms=2.0,
            solar_rad_mj=15.0,
            latitude_deg=30.0,
            elevation_m=25.0,
            day_of_year=100,
        )

    with pytest.raises(InvalidWeatherError):
        compute(
            t_max_c=10.0,
            t_min_c=20.0,
            rh_mean_pct=50.0,
            wind_speed_ms=2.0,
            solar_rad_mj=15.0,
            latitude_deg=30.0,
            elevation_m=25.0,
            day_of_year=100,
        )

    with pytest.raises(InvalidWeatherError):
        compute(
            t_max_c=25.0,
            t_min_c=15.0,
            rh_mean_pct=120.0,
            wind_speed_ms=2.0,
            solar_rad_mj=15.0,
            latitude_deg=30.0,
            elevation_m=25.0,
            day_of_year=100,
        )

    with pytest.raises(InvalidWeatherError):
        compute(
            t_max_c=25.0,
            t_min_c=15.0,
            rh_mean_pct=50.0,
            wind_speed_ms=-1.0,
            solar_rad_mj=15.0,
            latitude_deg=30.0,
            elevation_m=25.0,
            day_of_year=100,
        )
