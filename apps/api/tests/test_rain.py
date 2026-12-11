import pytest

from modules.decision.rain import effective_rain_mm


def test_effective_rain_all_branches() -> None:
    """Effective rainfall handles prob < 30, >= 70, between, and None/0 inputs."""
    assert effective_rain_mm(10.0, 20) == 0.0
    assert effective_rain_mm(10.0, 70) == pytest.approx(8.0)
    assert effective_rain_mm(10.0, 50) == pytest.approx(3.0)
    assert effective_rain_mm(None, 80) == 0.0
    assert effective_rain_mm(0.0, 80) == 0.0
    assert effective_rain_mm(10.0, None) == 0.0
