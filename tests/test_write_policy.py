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
build_zone_power_payload = MODULE.build_zone_power_payload
build_zone_mode_payload = MODULE.build_zone_mode_payload
build_zone_speed_payload = MODULE.build_zone_speed_payload
allowed_zone_speeds = MODULE.allowed_zone_speeds
validate_zone_setpoint_request = MODULE.validate_zone_setpoint_request
validate_zone_power_request = MODULE.validate_zone_power_request
validate_zone_mode_request = MODULE.validate_zone_mode_request
validate_zone_speed_request = MODULE.validate_zone_speed_request
validate_zone_setpoint_limits = MODULE.validate_zone_setpoint_limits
validate_zone_setpoint_response = MODULE.validate_zone_setpoint_response
validate_zone_power_response = MODULE.validate_zone_power_response
validate_zone_mode_response = MODULE.validate_zone_mode_response
validate_zone_speed_response = MODULE.validate_zone_speed_response
build_zone_sleep_payload = MODULE.build_zone_sleep_payload
validate_zone_sleep_request = MODULE.validate_zone_sleep_request
validate_zone_sleep_response = MODULE.validate_zone_sleep_response
allowed_zone_stages = MODULE.allowed_zone_stages
build_zone_stage_payload = MODULE.build_zone_stage_payload
validate_zone_stage_request = MODULE.validate_zone_stage_request
validate_zone_stage_write_response = MODULE.validate_zone_stage_write_response
validate_zone_stage_response = MODULE.validate_zone_stage_response
build_zone_eco_adapt_payload = MODULE.build_zone_eco_adapt_payload
validate_zone_eco_adapt_request = MODULE.validate_zone_eco_adapt_request
validate_zone_eco_adapt_write_response = MODULE.validate_zone_eco_adapt_write_response
validate_zone_eco_adapt_response = MODULE.validate_zone_eco_adapt_response
build_zone_antifreeze_payload = MODULE.build_zone_antifreeze_payload
validate_zone_antifreeze_request = MODULE.validate_zone_antifreeze_request
validate_zone_antifreeze_write_response = MODULE.validate_zone_antifreeze_write_response
validate_zone_antifreeze_response = MODULE.validate_zone_antifreeze_response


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

    def test_accepts_only_one_zone_power_state(self) -> None:
        self.assertEqual(
            validate_zone_power_request("PUT", "/hvac", {"systemID": 1, "zoneID": 3, "on": 1}),
            {"systemID": 1, "zoneID": 3, "on": 1},
        )
        self.assertEqual(
            build_zone_power_payload(1, 3, False),
            {"systemID": 1, "zoneID": 3, "on": 0},
        )

    def test_rejects_invalid_power_state_values(self) -> None:
        for value in (2, -1, 1.0, "1", None):
            with self.subTest(value=value):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_power_payload(1, 3, value)

    def test_rejects_extra_fields_in_power_state_write(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_power_request("PUT", "/hvac", {"systemID": 1, "zoneID": 3, "on": 1, "mode": 3})

    def test_accepts_matching_power_state_acknowledgement(self) -> None:
        validate_zone_power_response(
            {"data": [{"systemID": 1, "zoneID": 3, "on": 0}]},
            1, 3, False,
        )

    def test_rejects_mismatched_power_state_acknowledgement(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_power_response(
                {"data": [{"systemID": 1, "zoneID": 3, "on": 1}]},
                1, 3, False,
            )

    def test_rejects_power_state_acknowledgement_for_other_zone(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_power_response(
                {"data": [{"systemID": 1, "zoneID": 4, "on": 0}]},
                1, 3, False,
            )

    def test_accepts_only_advertised_zone_mode_and_enables_zone(self) -> None:
        self.assertEqual(
            validate_zone_mode_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 1, "mode": 3}, {2, 3}),
            {"systemID": 1, "zoneID": 2, "on": 1, "mode": 3},
        )

    def test_rejects_mode_not_advertised_for_zone(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_mode_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 1, "mode": 2}, {3})

    def test_rejects_mode_write_without_on_one(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_mode_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 0, "mode": 3}, {3})

    def test_rejects_extra_fields_in_mode_write(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_mode_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 1, "mode": 3, "speed": 2}, {3})

    def test_accepts_matching_mode_acknowledgement(self) -> None:
        validate_zone_mode_response(
            {"data": [{"systemID": 1, "zoneID": 2, "on": 1, "mode": 3}]},
            1, 2, 3,
        )

    def test_rejects_mode_acknowledgement_for_different_zone(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_mode_response(
                {"data": [{"systemID": 1, "zoneID": 4, "on": 1, "mode": 3}]},
                1, 2, 3,
            )

    def test_rejects_mismatched_mode_acknowledgement(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_mode_response(
                {"data": [{"systemID": 1, "zoneID": 2, "on": 1, "mode": 2}]},
                1, 2, 3,
            )

    def test_sleep_write_accepts_only_documented_values_and_preserves_power(self) -> None:
        for on in (0, 1):
            for sleep in (0, 30, 60, 90):
                with self.subTest(on=on, sleep=sleep):
                    payload = validate_zone_sleep_request(
                        "PUT",
                        "/hvac",
                        {"systemID": 1, "zoneID": 2, "on": on, "sleep": sleep},
                    )
                    self.assertEqual(
                        payload,
                        {"systemID": 1, "zoneID": 2, "on": on, "sleep": sleep},
                    )

    def test_sleep_write_rejects_unsupported_values(self) -> None:
        for sleep in (15, 45, 120, -1, True, "30"):
            with self.subTest(sleep=sleep):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_sleep_payload(1, 2, 1, sleep)

    def test_sleep_write_rejects_invalid_power_state(self) -> None:
        for on in (2, -1, 1.0, "1", None):
            with self.subTest(on=on):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_sleep_payload(1, 2, on, 30)

    def test_sleep_write_rejects_extra_fields_and_wrong_method(self) -> None:
        body = {"systemID": 1, "zoneID": 2, "on": 0, "sleep": 30}
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_sleep_request("POST", "/hvac", body)
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_sleep_request("PUT", "/iaq", body)
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_sleep_request("PUT", "/hvac", {**body, "speed": 2})

    def test_sleep_write_response_confirms_target_sleep_and_unchanged_power(self) -> None:
        for on in (0, 1):
            with self.subTest(on=on):
                validate_zone_sleep_response(
                    {"data": [{"systemID": 1, "zoneID": 2, "on": on, "sleep": 60}]},
                    1, 2, on, 60,
                )

    def test_sleep_write_response_rejects_wrong_zone_or_values(self) -> None:
        invalid_responses = (
            {"data": [{"systemID": 1, "zoneID": 3, "on": 1, "sleep": 30}]},
            {"data": [{"systemID": 1, "zoneID": 2, "on": 0, "sleep": 30}]},
            {"data": [{"systemID": 1, "zoneID": 2, "on": 1, "sleep": 60}]},
        )
        for response in invalid_responses:
            with self.subTest(response=response):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_sleep_response(response, 1, 2, 1, 30)

    def test_sleep_write_response_rejects_api_errors(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_sleep_response(
                {"errors": [{"error": "invalid sleep"}]},
                1, 2, 1, 30,
            )

    def test_allowed_zone_speeds_use_explicit_values(self) -> None:
        self.assertEqual(allowed_zone_speeds({"speed_values": [0, 1, 2, 3]}), {0, 1, 2, 3})

    def test_allowed_zone_speeds_derive_range_from_speed_count(self) -> None:
        self.assertEqual(allowed_zone_speeds({"speeds": 3, "speed": 2}), {1, 2, 3})
        self.assertEqual(allowed_zone_speeds({"speeds": 3, "speed": 0}), {0, 1, 2, 3})

    def test_allowed_zone_speeds_fall_back_to_current_speed_only(self) -> None:
        self.assertEqual(allowed_zone_speeds({"speed": 2}), {2})

    def test_accepts_only_advertised_speed_for_zone(self) -> None:
        self.assertEqual(
            validate_zone_speed_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 1, "speed": 2}, {0, 1, 2, 3}),
            {"systemID": 1, "zoneID": 2, "on": 1, "speed": 2},
        )

    def test_rejects_speed_not_advertised_for_zone(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_speed_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 1, "speed": 4}, {0, 1, 2, 3})

    def test_rejects_speed_write_without_on_one(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_speed_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 0, "speed": 2}, {1, 2, 3})

    def test_rejects_extra_fields_in_speed_write(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_speed_request("PUT", "/hvac", {"systemID": 1, "zoneID": 2, "on": 1, "speed": 2, "mode": 3}, {1, 2, 3})

    def test_accepts_matching_speed_acknowledgement(self) -> None:
        validate_zone_speed_response(
            {"data": [{"systemID": 1, "zoneID": 2, "on": 1, "speed": 2}]},
            1, 2, 2,
        )

    def test_rejects_mismatched_speed_acknowledgement(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_speed_response(
                {"data": [{"systemID": 1, "zoneID": 2, "on": 1, "speed": 3}]},
                1, 2, 2,
            )

    def test_rejects_speed_acknowledgement_for_other_zone(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_speed_response(
                {"data": [{"systemID": 1, "zoneID": 3, "on": 1, "speed": 2}]},
                1, 2, 2,
            )

    def test_accepts_zone_temperature_bounds_inclusive(self) -> None:
        zone = {"minTemp": 16.0, "maxTemp": 29.0}
        validate_zone_setpoint_limits(zone, 16.0)
        validate_zone_setpoint_limits(zone, 29.0)

    def test_rejects_setpoint_outside_zone_temperature_bounds(self) -> None:
        zone = {"minTemp": 16.0, "maxTemp": 29.0}
        for value in (15.5, 29.5):
            with self.subTest(value=value):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_setpoint_limits(zone, value)

    def test_uses_entity_default_temperature_bounds(self) -> None:
        validate_zone_setpoint_limits({}, 22.0)
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_setpoint_limits({}, 31.0)

    def test_accepts_matching_hvac_write_acknowledgement(self) -> None:
        validate_zone_setpoint_response(
            {"data": [{"systemID": 1, "zoneID": 3, "setpoint": 22.5}]},
            1,
            3,
        )

    def test_rejects_write_error_response(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_setpoint_response(
                {"errors": [{"error": "invalid setpoint"}]},
                1,
                3,
            )

    def test_rejects_response_for_different_zone(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_setpoint_response(
                {"data": [{"systemID": 1, "zoneID": 4, "setpoint": 22.5}]},
                1,
                3,
            )

    def test_rejects_response_without_setpoint_confirmation(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_setpoint_response(
                {"data": [{"systemID": 1, "zoneID": 3}]},
                1,
                3,
            )

    def test_rejects_non_finite_setpoints(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_setpoint_payload(1, 2, value)


    def test_allowed_zone_stages_support_documented_and_legacy_field_casing(self) -> None:
        self.assertEqual(allowed_zone_stages({"heatstages": 1}, "heatstage"), {1})
        self.assertEqual(allowed_zone_stages({"heatstages": 2}, "heatstage"), {1, 2})
        self.assertEqual(allowed_zone_stages({"heatstages": 3}, "heatstage"), {1, 2, 3})
        self.assertEqual(allowed_zone_stages({"coldstages": 3}, "coldstage"), {1, 2, 3})
        self.assertEqual(allowed_zone_stages({"heatStages": 3}, "heatstage"), {1, 2, 3})
        self.assertEqual(allowed_zone_stages({"coldStages": 2}, "coldstage"), {1, 2})
        self.assertEqual(allowed_zone_stages({}, "heatstage"), set())
        self.assertEqual(allowed_zone_stages({"heatstages": 4}, "heatstage"), set())
        self.assertEqual(allowed_zone_stages({"heatstages": True}, "heatstage"), set())
        self.assertEqual(allowed_zone_stages({"heatstages": 3}, "other"), set())

    def test_stage_write_builds_exact_single_zone_payload(self) -> None:
        self.assertEqual(
            build_zone_stage_payload(1, 2, "heatstage", 3, {1, 2, 3}),
            {"systemID": 1, "zoneID": 2, "heatstage": 3},
        )
        self.assertEqual(
            build_zone_stage_payload(1, 2, "coldstage", 2, {1, 2}),
            {"systemID": 1, "zoneID": 2, "coldstage": 2},
        )

    def test_stage_write_accepts_only_advertised_heat_or_cold_stage(self) -> None:
        self.assertEqual(
            validate_zone_stage_request(
                "PUT", "/hvac",
                {"systemID": 1, "zoneID": 2, "heatstage": 3},
                "heatstage", {1, 2, 3},
            ),
            {"systemID": 1, "zoneID": 2, "heatstage": 3},
        )
        self.assertEqual(
            validate_zone_stage_request(
                "PUT", "/hvac",
                {"systemID": 1, "zoneID": 2, "coldstage": 2},
                "coldstage", {1, 2},
            ),
            {"systemID": 1, "zoneID": 2, "coldstage": 2},
        )

    def test_stage_write_rejects_unadvertised_or_extra_fields(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_stage_request(
                "PUT", "/hvac",
                {"systemID": 1, "zoneID": 2, "heatstage": 3},
                "heatstage", {1, 2},
            )
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_stage_request(
                "PUT", "/hvac",
                {"systemID": 1, "zoneID": 2, "heatstage": 3, "on": 1},
                "heatstage", {1, 2, 3},
            )
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_stage_request(
                "POST", "/hvac",
                {"systemID": 1, "zoneID": 2, "heatstage": 3},
                "heatstage", {1, 2, 3},
            )
        with self.assertRaises(AirzoneWritePolicyError):
            build_zone_stage_payload(1, 2, "mode", 3, {1, 2, 3})
        with self.assertRaises(AirzoneWritePolicyError):
            build_zone_stage_payload(1, 2, "heatstage", True, {1, 2, 3})

    def test_stage_write_acknowledgement_accepts_system_parameter_response(self) -> None:
        # The manual specifies HTTP 200 and system parameters, not a fixed
        # data[0] object containing every field written.
        validate_zone_stage_write_response(
            {"data": [{"systemID": 1, "zoneID": 2, "heatstage": 3}]}
        )

    def test_stage_write_acknowledgement_rejects_api_errors(self) -> None:
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_stage_write_response(
                {"errors": [{"error": "zoneid not available"}]}
            )

    def test_stage_readback_confirms_documented_lowercase_stage_fields(self) -> None:
        validate_zone_stage_response(
            {"systemID": 1, "zoneID": 2, "on": 0, "heatstage": 3},
            1, 2, "heatstage", 3, 0,
        )
        validate_zone_stage_response(
            {"systemID": 1, "zoneID": 2, "on": 1, "coldstage": 2},
            1, 2, "coldstage", 2, 1,
        )

    def test_stage_readback_supports_legacy_camel_case_fields(self) -> None:
        validate_zone_stage_response(
            {"systemID": 1, "zoneID": 2, "on": 1, "heatStage": 3},
            1, 2, "heatstage", 3, 1,
        )
        validate_zone_stage_response(
            {"systemID": 1, "zoneID": 2, "on": 1, "coldStage": 2},
            1, 2, "coldstage", 2, 1,
        )

    def test_stage_readback_rejects_mismatched_zone_stage_or_power(self) -> None:
        invalid_cases = (
            ({"systemID": 1, "zoneID": 3, "on": 1, "heatstage": 3}, 1, 2, "heatstage", 3, 1),
            ({"systemID": 1, "zoneID": 2, "on": 1, "heatstage": 2}, 1, 2, "heatstage", 3, 1),
            ({"systemID": 1, "zoneID": 2, "on": 1, "heatstage": 3}, 1, 2, "heatstage", 3, 0),
        )
        for zone, system_id, zone_id, field, stage, expected_on in invalid_cases:
            with self.subTest(zone=zone):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_stage_response(
                        zone, system_id, zone_id, field, stage, expected_on
                    )


    def test_eco_adapt_payload_allows_only_the_five_reported_values(self) -> None:
        for value in ("off", "manual", "a", "a_p", "a_pp"):
            with self.subTest(value=value):
                self.assertEqual(
                    build_zone_eco_adapt_payload(1, 2, value),
                    {"systemID": 1, "zoneID": 2, "eco_adapt": value},
                )

    def test_eco_adapt_payload_rejects_unknown_values_and_invalid_zone_ids(self) -> None:
        for value in ("auto", "A++", "a++", "", None):
            with self.subTest(value=value):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_eco_adapt_payload(1, 2, value)
        with self.assertRaises(AirzoneWritePolicyError):
            build_zone_eco_adapt_payload(0, 2, "a")
        with self.assertRaises(AirzoneWritePolicyError):
            build_zone_eco_adapt_payload(1, 0, "a")

    def test_eco_adapt_request_requires_exact_one_zone_put(self) -> None:
        body = {"systemID": 1, "zoneID": 2, "eco_adapt": "a_pp"}
        self.assertEqual(
            validate_zone_eco_adapt_request("PUT", "/hvac", body),
            body,
        )
        for method, path, invalid_body in (
            ("POST", "/hvac", body),
            ("PUT", "/iaq", body),
            ("PUT", "/hvac", {**body, "on": 1}),
            ("PUT", "/hvac", {**body, "mode": 3}),
        ):
            with self.subTest(method=method, path=path, body=invalid_body):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_eco_adapt_request(method, path, invalid_body)

    def test_eco_adapt_acknowledgement_rejects_api_errors(self) -> None:
        validate_zone_eco_adapt_write_response({"ok": True})
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_eco_adapt_write_response(
                {"errors": [{"error": "request malformed"}]}
            )

    def test_eco_adapt_readback_confirms_value_and_unchanged_power(self) -> None:
        for on in (0, 1):
            with self.subTest(on=on):
                validate_zone_eco_adapt_response(
                    {
                        "systemID": 1,
                        "zoneID": 2,
                        "on": on,
                        "eco_adapt": "a_pp",
                    },
                    1, 2, "a_pp", on,
                )

    def test_eco_adapt_readback_rejects_wrong_zone_value_or_power(self) -> None:
        invalid_cases = (
            ({"systemID": 1, "zoneID": 3, "on": 1, "eco_adapt": "a_pp"}, 1, 2, "a_pp", 1),
            ({"systemID": 1, "zoneID": 2, "on": 1, "eco_adapt": "a_p"}, 1, 2, "a_pp", 1),
            ({"systemID": 1, "zoneID": 2, "on": 0, "eco_adapt": "a_pp"}, 1, 2, "a_pp", 1),
        )
        for zone, system_id, zone_id, eco_adapt, expected_on in invalid_cases:
            with self.subTest(zone=zone):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_eco_adapt_response(
                        zone, system_id, zone_id, eco_adapt, expected_on
                    )


    def test_antifreeze_payload_accepts_only_boolean_states(self) -> None:
        self.assertEqual(
            build_zone_antifreeze_payload(1, 2, True),
            {"systemID": 1, "zoneID": 2, "antifreeze": 1},
        )
        self.assertEqual(
            build_zone_antifreeze_payload(1, 2, False),
            {"systemID": 1, "zoneID": 2, "antifreeze": 0},
        )
        self.assertEqual(
            build_zone_antifreeze_payload(1, 2, 1),
            {"systemID": 1, "zoneID": 2, "antifreeze": 1},
        )
        for invalid in (2, -1, "1", None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(AirzoneWritePolicyError):
                    build_zone_antifreeze_payload(1, 2, invalid)
        with self.assertRaises(AirzoneWritePolicyError):
            build_zone_antifreeze_payload(0, 2, 1)
        with self.assertRaises(AirzoneWritePolicyError):
            build_zone_antifreeze_payload(1, 0, 1)

    def test_antifreeze_request_requires_exact_one_zone_put(self) -> None:
        body = {"systemID": 1, "zoneID": 2, "antifreeze": 1}
        self.assertEqual(
            validate_zone_antifreeze_request("PUT", "/hvac", body),
            body,
        )
        for method, path, invalid_body in (
            ("POST", "/hvac", body),
            ("PUT", "/iaq", body),
            ("PUT", "/hvac", {**body, "on": 1}),
            ("PUT", "/hvac", {**body, "mode": 3}),
        ):
            with self.subTest(method=method, path=path, body=invalid_body):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_antifreeze_request(method, path, invalid_body)

    def test_antifreeze_acknowledgement_rejects_api_errors(self) -> None:
        validate_zone_antifreeze_write_response({"ok": True})
        with self.assertRaises(AirzoneWritePolicyError):
            validate_zone_antifreeze_write_response(
                {"errors": [{"error": "request malformed"}]}
            )

    def test_antifreeze_readback_confirms_value_and_unchanged_power(self) -> None:
        for on in (0, 1):
            for value in (0, 1):
                with self.subTest(on=on, value=value):
                    validate_zone_antifreeze_response(
                        {
                            "systemID": 1,
                            "zoneID": 2,
                            "on": on,
                            "antifreeze": value,
                        },
                        1, 2, value, on,
                    )

    def test_antifreeze_readback_rejects_wrong_zone_value_or_power(self) -> None:
        invalid_cases = (
            ({"systemID": 1, "zoneID": 3, "on": 1, "antifreeze": 1}, 1, 2, 1, 1),
            ({"systemID": 1, "zoneID": 2, "on": 1, "antifreeze": 0}, 1, 2, 1, 1),
            ({"systemID": 1, "zoneID": 2, "on": 0, "antifreeze": 1}, 1, 2, 1, 1),
        )
        for zone, system_id, zone_id, value, expected_on in invalid_cases:
            with self.subTest(zone=zone):
                with self.assertRaises(AirzoneWritePolicyError):
                    validate_zone_antifreeze_response(
                        zone, system_id, zone_id, value, expected_on
                    )


if __name__ == "__main__":
    unittest.main()
