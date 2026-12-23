"""Fixtures: enigma2 with CamAlert in it, next to pretended cameras, MQTT and Home Assistant."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pytest  # noqa: E402

import farm  # noqa: E402

PREFIX = os.environ.get("CAMALERT_FARM_NAME", "camalert-farm") + "-fakes"


@pytest.fixture
def fakes(dut):
    pretended = farm.Fakes(dut, PREFIX)
    yield pretended
    pretended.container.remove()


@pytest.fixture
def camalert(dut, screens, fakes):
    """CamAlert, not started yet: call `camalert.start(...)` with the settings of the test."""
    return farm.CamAlert(dut, screens, fakes)
