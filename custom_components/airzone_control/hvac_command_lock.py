from __future__ import annotations

from functools import wraps
from math import isclose


def serialize_hvac_command(method):
    """Serialize a complete HVAC write and its confirmation sequence."""

    @wraps(method)
    async def wrapper(self, *args, **kwargs):
        async with self._hvac_command_lock:
            self._hvac_command_generation += 1
            self._pending_hvac_commands += 1
            try:
                return await method(self, *args, **kwargs)
            finally:
                self._pending_hvac_commands = max(
                    0, self._pending_hvac_commands - 1
                )

    return wrapper


def periodic_refresh_overlapped_command(
    generation_at_start: int,
    generation_now: int,
    command_in_progress: bool,
) -> bool:
    """Return whether a command overlapped a periodic refresh."""
    return command_in_progress or generation_at_start != generation_now


def hvac_readback_matches(
    zone_data: dict | None,
    expected_values: dict[str, int | float | str],
) -> bool:
    """Return whether a zone readback confirms all requested HVAC fields."""
    if not isinstance(zone_data, dict):
        return False

    for field, expected in expected_values.items():
        actual = zone_data.get(field)
        if actual is None:
            return False
        try:
            if isinstance(expected, str):
                if str(actual).casefold() != expected.casefold():
                    return False
            elif isinstance(expected, int) and not isinstance(expected, bool):
                if int(actual) != expected:
                    return False
            else:
                if not isclose(float(actual), float(expected), abs_tol=0.05):
                    return False
        except (TypeError, ValueError):
            return False
    return True



def build_zone_readback_payload(system_id: int, zone_id: int) -> dict[str, int]:
    """Build the documented Local API read request for exactly one HVAC zone."""
    if isinstance(system_id, bool) or isinstance(zone_id, bool):
        raise ValueError("Airzone system and zone identifiers must be integers")

    try:
        sid = int(system_id)
        zid = int(zone_id)
    except (TypeError, ValueError) as err:
        raise ValueError("Airzone system and zone identifiers must be integers") from err

    if sid <= 0 or zid <= 0:
        raise ValueError("A scoped HVAC read requires positive systemID and zoneID")

    if isinstance(system_id, float) and not system_id.is_integer():
        raise ValueError("Airzone systemID must be a whole number")
    if isinstance(zone_id, float) and not zone_id.is_integer():
        raise ValueError("Airzone zoneID must be a whole number")

    return {"systemID": sid, "zoneID": zid}


def merge_hvac_zone_snapshot(
    current_data: dict[tuple[int, int], dict] | None,
    updated_zone: dict,
    preserve_fields: tuple[str, ...] = (),
) -> dict[tuple[int, int], dict]:
    """Merge a partial one-zone readback without discarding cached zone fields."""
    if not isinstance(updated_zone, dict):
        raise ValueError("The HVAC readback must contain one zone object")

    try:
        sid = int(updated_zone.get("systemID"))
        zid = int(updated_zone.get("zoneID"))
    except (TypeError, ValueError) as err:
        raise ValueError("The HVAC readback zone must include valid identifiers") from err

    if sid <= 0 or zid <= 0:
        raise ValueError("The HVAC readback zone identifiers must be positive")

    merged = dict(current_data or {})
    zone_key = (sid, zid)
    merged_zone = dict(merged.get(zone_key) or {})
    preserved = {
        field: merged_zone[field]
        for field in preserve_fields
        if field in merged_zone
    }
    merged_zone.update(updated_zone)
    merged_zone.update(preserved)
    merged[zone_key] = merged_zone
    return merged



def preserve_off_zone_setpoints(
    current_data: dict[tuple[int, int], dict] | None,
    updated_data: dict[tuple[int, int], dict],
) -> dict[tuple[int, int], dict]:
    """Keep the last confirmed target setpoint while a zone is OFF.

    Some Local API readbacks report a fallback setpoint after power-off even
    though the target accepted while the zone was active remains stored by the
    controller. Explicit setpoint writes update the cached value first; this
    helper carries that value through subsequent full HVAC polls while OFF.
    """
    current = current_data or {}
    preserved: dict[tuple[int, int], dict] = {}

    for zone_key, updated_zone in updated_data.items():
        zone = dict(updated_zone)
        previous_zone = current.get(zone_key)
        if isinstance(previous_zone, dict) and previous_zone.get("setpoint") is not None:
            try:
                zone_is_off = int(zone.get("on", 1)) == 0
            except (TypeError, ValueError):
                zone_is_off = False
            if zone_is_off:
                zone["setpoint"] = previous_zone["setpoint"]
        preserved[zone_key] = zone

    return preserved
