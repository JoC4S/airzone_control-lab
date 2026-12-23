from __future__ import annotations

from functools import wraps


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
