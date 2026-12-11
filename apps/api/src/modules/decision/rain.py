"""Effective rainfall planning approximation."""


def effective_rain_mm(precip_mm: float | None, precip_prob_pct: int | None) -> float:
    """Compute effective rainfall (mm) for irrigation planning.

    Note: This is a planning approximation based on forecast probability and volume,
    NOT the full USDA Soil Conservation Service (SCS) soil-accounting method.
    - If precip_prob_pct < 30%: effective = 0.0 (unreliable rain is ignored)
    - If precip_prob_pct >= 70%: effective = precip_mm * 0.8 (80% effectiveness)
    - Between 30% and 69%: effective = precip_mm * (precip_prob_pct / 100) * 0.6
    """
    if precip_mm is None or precip_mm <= 0.0 or precip_prob_pct is None:
        return 0.0

    if precip_prob_pct < 30:
        return 0.0
    if precip_prob_pct >= 70:
        return precip_mm * 0.8
    return precip_mm * (precip_prob_pct / 100.0) * 0.6
