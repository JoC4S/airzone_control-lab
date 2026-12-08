from __future__ import annotations

import importlib.util
from enum import Enum
from pathlib import Path
import sys
import types
import unittest


class HVACMode(str, Enum):
    OFF = "off"
    HEAT = "heat"
    COOL = "cool"
    FAN_ONLY = "fan_only"
    DRY = "dry"
    AUTO = "auto"


def load_api_modes():
    """Load api_modes.py with a tiny HVACMode stub; HA is not installed in CI."""
    module_names = (
        "homeassistant",
        "homeassistant.components",
        "homeassistant.components.climate",
        "homeassistant.components.climate.const",
    )
    previous = {name: sys.modules.get(name) for name in module_names}

    homeassistant = types.ModuleType("homeassistant")
    homeassistant.__path__ = []
    components = types.ModuleType("homeassistant.components")
    components.__path__ = []
    climate = types.ModuleType("homeassistant.components.climate")
    climate.__path__ = []
    const = types.ModuleType("homeassistant.components.climate.const")
    const.HVACMode = HVACMode

    sys.modules.update(
        {
            "homeassistant": homeassistant,
            "homeassistant.components": components,
            "homeassistant.components.climate": climate,
            "homeassistant.components.climate.const": const,
        }
    )
    try:
        path = (
            Path(__file__).resolve().parents[1]
            / "custom_components"
            / "airzone_control"
            / "api_modes.py"
        )
        spec = importlib.util.spec_from_file_location("airzone_api_modes_lab", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load Airzone API modes from {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old_module in previous.items():
            if old_module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old_module


MODULE = load_api_modes()
power_control_hvac_mode_for_zone = MODULE.power_control_hvac_mode_for_zone


class PowerControlModeTests(unittest.TestCase):
    def test_on_zone_exposes_off_and_only_current_mode(self) -> None:
        self.assertEqual(
            power_control_hvac_mode_for_zone(
                {"modes": [2, 3, 4], "mode": 3, "on": 1}
            ),
            HVACMode.HEAT,
        )

    def test_supported_modes_are_returned_for_a_zone(self) -> None:
        self.assertEqual(
            MODULE.allowed_hvac_modes_for_zone(
                {"modes": [2, 3, 4], "mode": 3, "on": 1}
            ),
            [HVACMode.OFF, HVACMode.COOL, HVACMode.HEAT, HVACMode.FAN_ONLY],
        )

    def test_missing_mode_list_does_not_invent_alternative_modes(self) -> None:
        self.assertEqual(
            MODULE.allowed_hvac_modes_for_zone({"mode": 3, "on": 1}),
            [HVACMode.OFF, HVACMode.HEAT],
        )
    def test_off_zone_retains_last_reported_mode(self) -> None:
        self.assertEqual(
            power_control_hvac_mode_for_zone(
                {"modes": [2, 3, 4], "mode": 3, "on": 0}
            ),
            HVACMode.HEAT,
        )

    def test_single_supported_mode_can_be_restored_without_mode_change(self) -> None:
        self.assertEqual(
            power_control_hvac_mode_for_zone({"modes": [3], "on": 0}),
            HVACMode.HEAT,
        )

    def test_ambiguous_off_zone_does_not_guess_a_mode(self) -> None:
        self.assertIsNone(
            power_control_hvac_mode_for_zone({"modes": [2, 3], "mode": 1, "on": 0})
        )

    def test_zone_with_no_operating_mode_does_not_expose_turn_on(self) -> None:
        self.assertIsNone(
            power_control_hvac_mode_for_zone({"modes": [0, 1], "on": 0})
        )


if __name__ == "__main__":
    unittest.main()
