from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "airzone_control"
    / "write_policy.py"
)
SPEC = importlib.util.spec_from_file_location("airzone_write_policy_lab", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load Airzone write policy from {MODULE_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

AirzoneWritePolicyError = MODULE.AirzoneWritePolicyError
build_zone_setpoint_payload = MODULE.build_zone_setpoint_payload
validate_zone_setpoint_request = MODULE.validate_zone_setpoint_request


class AirzoneWritePolicyTests(unittest.TestCase):
    def test_accepts_only_one_zone_setpoint(self) -> None:
        payload = validate_zone_setpoint_request(
            "PUT",
            "/hvac",
            {"systemID": 1, "zoneID": 3, "setpoint": 22.5},
        )
        self.assertEqual(payload, {"systemID": 1, "zoneID": 3, "setpoint": 22.5})

    def test_rejects_post_writes(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_setpoint_request(
                "POST", "/hvac",
                {"systemID": 1, "zoneID": 3, "setpoint": 22.5},
            )

    def test_rejects_non_hvac_path(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_setpoint_request(
                "PUT", "/iaq",
                {"systemID": 1, "zoneID": 3, "setpoint": 22.5},
            )

    def test_rejects_any_extra_control_field(self) -> None:
        for extra in ({"on": 0}, {"mode": 2}, {"speed": 3}):
            body = {"systemID": 1, "zoneID": 3, "setpoint": 22.5, **extra}
            with self.subTest(extra=extra):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_setpoint_request("PUT", "/hvac", body)

    def test_rejects_broadcast_or_invalid_zone_ids(self) -> None:
        for system_id, zone_id in ((0, 3), (1, 0), (-1, 2)):
            with self.subTest(system_id=system_id, zone_id=zone_id):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_setpoint_payload(system_id, zone_id, 22.0)

    def test_rejects_non_finite_setpoints(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_setpoint_payload(1, 2, value)


if __name__ == "__main__":
    unittest.main()
