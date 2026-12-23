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
    expected_values: dict[str, int | float],
) -> bool:
    """Return whether a zone readback confirms all requested HVAC fields."""
    if not isinstance(zone_data, dict):
        return False

    for field, expected in expected_values.items():
        actual = zone_data.get(field)
        if actual is None:
            return False
        try:
            if isinstance(expected, int) and not isinstance(expected, bool):
                if int(actual) != expected:
                    return False
            else:
                if not isclose(float(actual), float(expected), abs_tol=0.05):
                    return False
        except (TypeError, ValueError):
            return False
    return True
