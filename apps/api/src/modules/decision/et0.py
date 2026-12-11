"""FAO-56 Penman-Monteith reference evapotranspiration (ET₀) engine.

Implements FAO Irrigation and Drainage Paper No. 56 (Allen et al., 1998):
- Eq. 6  (p. 17): Penman-Monteith daily ET₀
- Eq. 7  (p. 31): Atmospheric pressure P from elevation z
- Eq. 8  (p. 32): Psychrometric constant gamma
- Eq. 9  (p. 33): Mean air temperature Tmean
- Eq. 11 (p. 36): Saturation vapour pressure e°(T)
- Eq. 12 (p. 36): Mean saturation vapour pressure es
- Eq. 13 (p. 37): Slope of saturation vapour pressure curve Delta
- Eq. 19 (p. 39): Actual vapour pressure ea from RHmean
- Eq. 21-25 (p. 46-47): Extraterrestrial radiation Ra
- Eq. 37 (p. 51): Clear-sky solar radiation Rso
- Eq. 38 (p. 51): Net shortwave radiation Rns (alpha = 0.23)
- Eq. 39 (p. 52): Net longwave radiation Rnl
- Eq. 40 (p. 53): Net radiation Rn = Rns - Rnl
- Eq. 42 (p. 56): Soil heat flux G = 0 for daily (24h) timestep
"""

import math
from dataclasses import dataclass

from shared.exceptions import AppError

STEFAN_BOLTZMANN_MJ = 4.903e-9  # MJ K^-4 m^-2 day^-1 (FAO-56 Eq. 39)
SOLAR_CONSTANT_GSC = 0.0820  # MJ m^-2 min^-1 (FAO-56 Eq. 21)
GRASS_ALBEDO = 0.23  # Reference grass albedo alpha (FAO-56 Eq. 38)


class InvalidWeatherError(AppError):
    """Raised when required weather inputs for ET₀ computation are missing or invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, code="invalid_weather", status_code=422)


@dataclass(frozen=True)
class Et0Breakdown:
    """Full FAO-56 Penman-Monteith intermediate and output values for traceability.

    Intermediate symbols correspond to FAO-56 notation:
    - delta: Delta (kPa/°C)
    - gamma: gamma (kPa/°C)
    - rn: Rn (MJ/m²/day)
    - rns: Rns (MJ/m²/day)
    - rnl: Rnl (MJ/m²/day)
    - ra: Ra (MJ/m²/day)
    - rso: Rso (MJ/m²/day)
    - u2: u2 (m/s at 2m)
    - es: es (kPa)
    - ea: ea (kPa)
    - vpd: es - ea (kPa)
    """

    delta: float
    gamma: float
    rn: float
    rns: float
    rnl: float
    ra: float
    rso: float
    u2: float
    es: float
    ea: float
    vpd: float
    et0_mm: float


def _saturation_vapour_pressure(temp_c: float) -> float:
    """FAO-56 Eq. 11: e°(T) = 0.6108 * exp(17.27 * T / (T + 237.3)) [kPa]."""
    return 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))


def compute_et0_breakdown(
    *,
    t_max_c: float | None,
    t_min_c: float | None,
    rh_mean_pct: float | None,
    wind_speed_ms: float | None,
    solar_rad_mj: float | None,
    latitude_deg: float | None,
    elevation_m: float | None,
    day_of_year: int | None,
) -> Et0Breakdown:
    """Compute FAO-56 Penman-Monteith daily ET₀ (mm/day) and full breakdown.

    All intermediates are kept at full IEEE-754 float64 precision; only the final
    et0_mm output is rounded to 2 decimal places.
    """
    required = {
        "t_max_c": t_max_c,
        "t_min_c": t_min_c,
        "rh_mean_pct": rh_mean_pct,
        "wind_speed_ms": wind_speed_ms,
        "solar_rad_mj": solar_rad_mj,
        "latitude_deg": latitude_deg,
        "elevation_m": elevation_m,
        "day_of_year": day_of_year,
    }
    missing = [name for name, val in required.items() if val is None]
    if missing:
        raise InvalidWeatherError(
            f"Missing required ET₀ weather/location inputs: {', '.join(missing)}"
        )

    tmax = float(t_max_c)  # type: ignore[arg-type]
    tmin = float(t_min_c)  # type: ignore[arg-type]
    rh_mean = float(rh_mean_pct)  # type: ignore[arg-type]
    u2 = float(wind_speed_ms)  # type: ignore[arg-type]
    rs = float(solar_rad_mj)  # type: ignore[arg-type]
    lat_deg = float(latitude_deg)  # type: ignore[arg-type]
    z = float(elevation_m)  # type: ignore[arg-type]
    j = int(day_of_year)  # type: ignore[arg-type]

    if tmax < tmin:
        raise InvalidWeatherError(f"t_max_c ({tmax}) cannot be less than t_min_c ({tmin}).")
    if not (0.0 <= rh_mean <= 100.0):
        raise InvalidWeatherError(f"rh_mean_pct ({rh_mean}) must be in [0, 100].")
    if u2 < 0.0:
        raise InvalidWeatherError(f"wind_speed_ms ({u2}) cannot be negative.")
    if rs < 0.0:
        raise InvalidWeatherError(f"solar_rad_mj ({rs}) cannot be negative.")
    if not (-90.0 <= lat_deg <= 90.0):
        raise InvalidWeatherError(f"latitude_deg ({lat_deg}) out of range [-90, 90].")
    if not (1 <= j <= 366):
        raise InvalidWeatherError(f"day_of_year ({j}) must be in [1, 366].")

    # FAO-56 Eq. 9: Mean daily air temperature
    t_mean = (tmax + tmin) / 2.0

    # FAO-56 Eq. 7 & Eq. 8: Atmospheric pressure P (kPa) and psychrometric constant gamma (kPa/°C)
    pressure_kpa = 101.3 * (((293.0 - 0.0065 * z) / 293.0) ** 5.26)
    gamma = 0.000665 * pressure_kpa

    # FAO-56 Eq. 11 & Eq. 12: Mean saturation vapour pressure es (kPa)
    e_tmax = _saturation_vapour_pressure(tmax)
    e_tmin = _saturation_vapour_pressure(tmin)
    es = (e_tmax + e_tmin) / 2.0

    # FAO-56 Eq. 13: Slope of saturation vapour pressure curve Δ (kPa/°C)
    delta = (4098.0 * _saturation_vapour_pressure(t_mean)) / ((t_mean + 237.3) ** 2)

    # FAO-56 Eq. 19: Actual vapour pressure ea (kPa) from RHmean
    ea = es * (rh_mean / 100.0)
    vpd = max(0.0, es - ea)

    # FAO-56 Eq. 21-25: Extraterrestrial radiation Ra (MJ/m²/day)
    phi = math.radians(lat_deg)  # Eq. 22
    dr = 1.0 + 0.033 * math.cos((2.0 * math.pi / 365.0) * j)  # Eq. 23
    declination = 0.409 * math.sin((2.0 * math.pi / 365.0) * j - 1.39)  # Eq. 24
    cos_omega_arg = max(-1.0, min(1.0, -math.tan(phi) * math.tan(declination)))
    omega_s = math.acos(cos_omega_arg)  # Eq. 25
    ra = (
        (24.0 * 60.0 / math.pi)
        * SOLAR_CONSTANT_GSC
        * dr
        * (
            omega_s * math.sin(phi) * math.sin(declination)
            + math.cos(phi) * math.cos(declination) * math.sin(omega_s)
        )
    )  # Eq. 21

    # FAO-56 Eq. 37: Clear-sky solar radiation Rso (MJ/m²/day)
    rso = (0.75 + 2.0e-5 * z) * ra

    # FAO-56 Eq. 38: Net shortwave radiation Rns (MJ/m²/day)
    rns = (1.0 - GRASS_ALBEDO) * rs

    # FAO-56 Eq. 39: Net longwave radiation Rnl (MJ/m²/day)
    # Clamp Rs/Rso to [0.25, 1.0] per FAO-56 recommendation (p. 52)
    rs_rso_ratio = (rs / rso) if rso > 0.0 else 0.25
    rs_rso_clamped = max(0.25, min(1.0, rs_rso_ratio))
    tmax_k4 = (tmax + 273.16) ** 4
    tmin_k4 = (tmin + 273.16) ** 4
    rnl = (
        STEFAN_BOLTZMANN_MJ
        * ((tmax_k4 + tmin_k4) / 2.0)
        * (0.34 - 0.14 * math.sqrt(max(0.0, ea)))
        * (1.35 * rs_rso_clamped - 0.35)
    )

    # FAO-56 Eq. 40: Net radiation Rn (MJ/m²/day)
    rn = rns - rnl

    # FAO-56 Eq. 42: G = 0 for daily timestep (FAO-56 p. 56)
    soil_heat_flux_g = 0.0

    # FAO-56 Eq. 6: Penman-Monteith reference evapotranspiration ET₀ (mm/day)
    numerator = (
        0.408 * delta * (rn - soil_heat_flux_g) + gamma * (900.0 / (t_mean + 273.0)) * u2 * vpd
    )
    denominator = delta + gamma * (1.0 + 0.34 * u2)
    et0_raw = numerator / denominator

    # Clamp negative ET₀ (e.g., negative Rn at high-latitude winter) to 0.0
    et0_mm = round(max(0.0, et0_raw), 2)

    return Et0Breakdown(
        delta=delta,
        gamma=gamma,
        rn=rn,
        rns=rns,
        rnl=rnl,
        ra=ra,
        rso=rso,
        u2=u2,
        es=es,
        ea=ea,
        vpd=vpd,
        et0_mm=et0_mm,
    )


def compute(
    *,
    t_max_c: float | None,
    t_min_c: float | None,
    rh_mean_pct: float | None,
    wind_speed_ms: float | None,
    solar_rad_mj: float | None,
    latitude_deg: float | None,
    elevation_m: float | None,
    day_of_year: int | None,
) -> float:
    """Compute FAO-56 Penman-Monteith ET₀ in mm/day (rounded to 2 decimals)."""
    return compute_et0_breakdown(
        t_max_c=t_max_c,
        t_min_c=t_min_c,
        rh_mean_pct=rh_mean_pct,
        wind_speed_ms=wind_speed_ms,
        solar_rad_mj=solar_rad_mj,
        latitude_deg=latitude_deg,
        elevation_m=elevation_m,
        day_of_year=day_of_year,
    ).et0_mm
