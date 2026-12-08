"""Strict allow-list for experimental Airzone Local API writes."""

from __future__ import annotations

from math import isfinite
from typing import Any


_ALLOWED_KEYS = frozenset({"systemID", "zoneID", "setpoint"})


class AirzoneWritePolicyError(ValueError):
    """Raised when a requested write exceeds the laboratory allow-list."""


def build_zone_setpoint_payload(
    system_id: int,
    zone_id: int,
    setpoint: float,
) -> dict[str, int | float]:
    """Build the only write payload permitted by the laboratory profile."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")

    if isinstance(setpoint, bool):
        raise AirzoneWritePolicyError("setpoint must be a finite number")
    try:
        value = float(setpoint)
    except (TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("setpoint must be a finite number") from err
    if not isfinite(value):
        raise AirzoneWritePolicyError("setpoint must be a finite number")

    return {"systemID": system_id, "zoneID": zone_id, "setpoint": value}


def validate_zone_setpoint_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> dict[str, int | float]:
    """Reject every write except PUT /hvac with exactly the setpoint fields."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError("Only PUT /hvac is permitted for laboratory writes")
    if not isinstance(body, dict) or frozenset(body) != _ALLOWED_KEYS:
        raise AirzoneWritePolicyError(
            "Only systemID, zoneID and setpoint are permitted in a write"
        )
    return build_zone_setpoint_payload(
        body["systemID"],
        body["zoneID"],
        body["setpoint"],
    )
