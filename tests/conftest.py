"""Shared pytest fixtures."""

from pathlib import Path

import pytest

from src.common.tariff import Tariff, load_tariff

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def demo_tariff() -> Tariff:
    """Illustrative tariff from tests/fixtures/tariff_demo.yaml (not NEPRA rates)."""
    return load_tariff(str(FIXTURES / "tariff_demo.yaml"))
