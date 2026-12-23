from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "airzone_control"
    / "hvac_command_lock.py"
)
SPEC = importlib.util.spec_from_file_location(
    "airzone_hvac_command_lock_lab", MODULE_PATH
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load HVAC command lock from {MODULE_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
serialize_hvac_command = MODULE.serialize_hvac_command
periodic_refresh_overlapped_command = MODULE.periodic_refresh_overlapped_command
hvac_readback_matches = MODULE.hvac_readback_matches
build_zone_readback_payload = MODULE.build_zone_readback_payload
merge_hvac_zone_snapshot = MODULE.merge_hvac_zone_snapshot
preserve_off_zone_setpoints = MODULE.preserve_off_zone_setpoints


class DummyCoordinator:
    def __init__(self) -> None:
        self._hvac_command_lock = asyncio.Lock()
        self._hvac_command_generation = 0
        self._pending_hvac_commands = 0
        self.active_commands = 0
        self.max_active_commands = 0

    @serialize_hvac_command
    async def command(
        self, name: str, delay: float, fail: bool = False
    ) -> str:
        self.active_commands += 1
        self.max_active_commands = max(
            self.max_active_commands, self.active_commands
        )
        try:
            await asyncio.sleep(delay)
            if fail:
                raise RuntimeError("simulated command failure")
            return name
        finally:
            self.active_commands -= 1

    @serialize_hvac_command
    async def hold(
        self, started: asyncio.Event, release: asyncio.Event
    ) -> None:
        started.set()
        await release.wait()


class HvacCommandLockTests(unittest.IsolatedAsyncioTestCase):
    async def test_commands_are_serialized(self) -> None:
        coordinator = DummyCoordinator()
        results = await asyncio.gather(
            coordinator.command("first", 0.02),
            coordinator.command("second", 0.02),
        )
        self.assertEqual(set(results), {"first", "second"})
        self.assertEqual(coordinator.max_active_commands, 1)
        self.assertEqual(coordinator._hvac_command_generation, 2)
        self.assertEqual(coordinator._pending_hvac_commands, 0)
        self.assertFalse(coordinator._hvac_command_lock.locked())

    async def test_pending_counter_covers_the_complete_command(self) -> None:
        coordinator = DummyCoordinator()
        started = asyncio.Event()
        release = asyncio.Event()
        task = asyncio.create_task(coordinator.hold(started, release))
        await started.wait()
        self.assertEqual(coordinator._pending_hvac_commands, 1)
        self.assertEqual(coordinator._hvac_command_generation, 1)
        self.assertTrue(coordinator._hvac_command_lock.locked())
        release.set()
        await task
        self.assertEqual(coordinator._pending_hvac_commands, 0)
        self.assertFalse(coordinator._hvac_command_lock.locked())

    async def test_failed_command_releases_lock_and_pending_counter(self) -> None:
        coordinator = DummyCoordinator()
        with self.assertRaisesRegex(RuntimeError, "simulated command failure"):
            await coordinator.command("failure", 0, fail=True)
        self.assertEqual(coordinator._pending_hvac_commands, 0)
        self.assertFalse(coordinator._hvac_command_lock.locked())

    def test_periodic_refresh_overlap_detection(self) -> None:
        self.assertFalse(periodic_refresh_overlapped_command(4, 4, False))
        self.assertTrue(periodic_refresh_overlapped_command(4, 5, False))
        self.assertTrue(periodic_refresh_overlapped_command(4, 4, True))

    def test_readback_requires_requested_power_state(self) -> None:
        self.assertFalse(hvac_readback_matches({"on": 0}, {"on": 1}))
        self.assertTrue(hvac_readback_matches({"on": "1"}, {"on": 1}))

    def test_readback_requires_all_requested_fields(self) -> None:
        self.assertFalse(
            hvac_readback_matches(
                {"on": 1, "mode": 2}, {"on": 1, "mode": 3}
            )
        )
        self.assertTrue(
            hvac_readback_matches(
                {"on": "1", "mode": "3"}, {"on": 1, "mode": 3}
            )
        )

    def test_readback_checks_setpoint_with_small_tolerance(self) -> None:
        self.assertFalse(hvac_readback_matches({"setpoint": 18}, {"setpoint": 16.0}))
        self.assertTrue(hvac_readback_matches({"setpoint": "16.02"}, {"setpoint": 16.0}))

    def test_readback_supports_textual_fields(self) -> None:
        self.assertTrue(
            hvac_readback_matches({"eco_adapt": "OFF"}, {"eco_adapt": "off"})
        )
        self.assertFalse(
            hvac_readback_matches({"eco_adapt": "eco"}, {"eco_adapt": "off"})
        )

    def test_scoped_readback_payload_requires_positive_identifiers(self) -> None:
        self.assertEqual(
            build_zone_readback_payload(1, 3),
            {"systemID": 1, "zoneID": 3},
        )
        with self.assertRaises(ValueError):
            build_zone_readback_payload(0, 3)
        with self.assertRaises(ValueError):
            build_zone_readback_payload(1, 0)
        with self.assertRaises(ValueError):
            build_zone_readback_payload(True, 1)

    def test_scoped_readback_merge_preserves_all_other_zones(self) -> None:
        current = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0},
            (1, 2): {"systemID": 1, "zoneID": 2, "on": 1},
            (2, 1): {"systemID": 2, "zoneID": 1, "on": 1},
        }
        updated = {
            "systemID": 1,
            "zoneID": 2,
            "on": 0,
            "setpoint": 16,
        }

        merged = merge_hvac_zone_snapshot(current, updated)

        self.assertEqual(merged[(1, 1)], current[(1, 1)])
        self.assertEqual(merged[(2, 1)], current[(2, 1)])
        self.assertEqual(merged[(1, 2)], updated)
        self.assertEqual(len(merged), 3)

    def test_scoped_partial_readback_preserves_missing_zone_fields(self) -> None:
        current = {
            (1, 2): {
                "systemID": 1,
                "zoneID": 2,
                "on": 0,
                "mode": 2,
                "roomTemp": 20.5,
                "setpoint": 16.0,
            }
        }
        partial = {
            "systemID": 1,
            "zoneID": 2,
            "setpoint": 19.0,
        }

        merged = merge_hvac_zone_snapshot(current, partial)

        self.assertEqual(merged[(1, 2)]["on"], 0)
        self.assertEqual(merged[(1, 2)]["mode"], 2)
        self.assertEqual(merged[(1, 2)]["roomTemp"], 20.5)
        self.assertEqual(merged[(1, 2)]["setpoint"], 19.0)

    def test_setpoint_readback_cannot_change_cached_power_state(self) -> None:
        current = {
            (1, 2): {
                "systemID": 1,
                "zoneID": 2,
                "on": 0,
                "setpoint": 16.0,
            }
        }
        response = {
            "systemID": 1,
            "zoneID": 2,
            "on": 1,
            "setpoint": 19.0,
        }

        merged = merge_hvac_zone_snapshot(
            current,
            response,
            preserve_fields=("on",),
        )

        self.assertEqual(merged[(1, 2)]["on"], 0)
        self.assertEqual(merged[(1, 2)]["setpoint"], 19.0)

    def test_power_readback_can_update_power_state(self) -> None:
        current = {
            (1, 2): {
                "systemID": 1,
                "zoneID": 2,
                "on": 0,
            }
        }
        response = {
            "systemID": 1,
            "zoneID": 2,
            "on": 1,
        }

        merged = merge_hvac_zone_snapshot(current, response)

        self.assertEqual(merged[(1, 2)]["on"], 1)


    def test_off_snapshot_preserves_last_confirmed_setpoint(self) -> None:
        current = {
            (1, 1): {
                "systemID": 1,
                "zoneID": 1,
                "on": 1,
                "setpoint": 19.0,
            }
        }
        updated = {
            (1, 1): {
                "systemID": 1,
                "zoneID": 1,
                "on": 0,
                "setpoint": 17.0,
                "heatsetpoint": 17.0,
                "coolsetpoint": 17.0,
            }
        }

        result = preserve_off_zone_setpoints(current, updated)

        self.assertEqual(result[(1, 1)]["setpoint"], 19.0)
        self.assertEqual(result[(1, 1)]["heatsetpoint"], 17.0)
        self.assertEqual(result[(1, 1)]["coolsetpoint"], 17.0)
        self.assertEqual(result[(1, 1)]["on"], 0)
        self.assertEqual(current[(1, 1)]["setpoint"], 19.0)

    def test_off_power_readback_preserves_cached_setpoint(self) -> None:
        current = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 1, "setpoint": 19.0}
        }
        off_readback = {
            "systemID": 1,
            "zoneID": 1,
            "on": 0,
            "setpoint": 17.0,
        }

        merged = merge_hvac_zone_snapshot(
            current,
            off_readback,
            preserve_fields=("setpoint",),
        )

        self.assertEqual(merged[(1, 1)]["on"], 0)
        self.assertEqual(merged[(1, 1)]["setpoint"], 19.0)

    def test_repeated_off_poll_keeps_preserved_setpoint(self) -> None:
        current = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0, "setpoint": 19.0}
        }
        updated = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0, "setpoint": 17.0}
        }

        result = preserve_off_zone_setpoints(current, updated)

        self.assertEqual(result[(1, 1)]["setpoint"], 19.0)

    def test_explicitly_updated_off_setpoint_is_retained_by_next_poll(self) -> None:
        current = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0, "setpoint": 21.0}
        }
        updated = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0, "setpoint": 17.0}
        }

        result = preserve_off_zone_setpoints(current, updated)

        self.assertEqual(result[(1, 1)]["setpoint"], 21.0)

    def test_active_snapshot_uses_webserver_setpoint(self) -> None:
        current = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0, "setpoint": 19.0}
        }
        updated = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 1, "setpoint": 18.0}
        }

        result = preserve_off_zone_setpoints(current, updated)

        self.assertEqual(result[(1, 1)]["setpoint"], 18.0)

    def test_off_setpoint_preservation_does_not_change_other_zones(self) -> None:
        current = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 1, "setpoint": 19.0}
        }
        updated = {
            (1, 1): {"systemID": 1, "zoneID": 1, "on": 0, "setpoint": 17.0},
            (1, 2): {"systemID": 1, "zoneID": 2, "on": 0, "setpoint": 16.0},
        }

        result = preserve_off_zone_setpoints(current, updated)

        self.assertEqual(result[(1, 1)]["setpoint"], 19.0)
        self.assertEqual(result[(1, 2)]["setpoint"], 16.0)


if __name__ == "__main__":
    unittest.main()
