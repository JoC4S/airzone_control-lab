"""Strict allow-list for experimental Airzone Local API writes."""

from __future__ import annotations

from math import isfinite
from typing import Any


_SETPOINT_KEYS = frozenset({"systemID", "zoneID", "setpoint"})
_POWER_KEYS = frozenset({"systemID", "zoneID", "on"})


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
    if not isinstance(body, dict) or frozenset(body) != _SETPOINT_KEYS:
        raise AirzoneWritePolicyError(
            "Only systemID, zoneID and setpoint are permitted in a write"
        )
    return build_zone_setpoint_payload(
        body["systemID"],
        body["zoneID"],
        body["setpoint"],
    )



def build_zone_power_payload(
    system_id: int,
    zone_id: int,
    on: bool | int,
) -> dict[str, int]:
    """Build the only power-state write permitted for one existing zone."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")

    if isinstance(on, bool):
        value = int(on)
    elif isinstance(on, int) and on in (0, 1):
        value = on
    else:
        raise AirzoneWritePolicyError("on must be exactly 0 or 1")

    return {"systemID": system_id, "zoneID": zone_id, "on": value}


def validate_zone_power_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> dict[str, int]:
    """Reject every power write except PUT /hvac with exact one-zone fields."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError("Only PUT /hvac is permitted for laboratory writes")
    if not isinstance(body, dict) or frozenset(body) != _POWER_KEYS:
        raise AirzoneWritePolicyError(
            "Only systemID, zoneID and on are permitted in a power-state write"
        )
    return build_zone_power_payload(
        body["systemID"],
        body["zoneID"],
        body["on"],
    )

def validate_zone_setpoint_limits(zone: dict[str, Any], setpoint: float) -> None:
    """Apply the same default min/max bounds exposed by the zone climate entity."""
    try:
        minimum_raw = zone.get("minTemp")
        if minimum_raw is None:
            minimum_raw = zone.get("mintemp")
        maximum_raw = zone.get("maxTemp")
        if maximum_raw is None:
            maximum_raw = zone.get("maxtemp")
        minimum = float(15 if minimum_raw is None else minimum_raw)
        maximum = float(30 if maximum_raw is None else maximum_raw)
        requested = float(setpoint)
    except (TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("Zone temperature limits or setpoint are invalid") from err

    if not all(isfinite(value) for value in (minimum, maximum, requested)):
        raise AirzoneWritePolicyError("Zone temperature limits and setpoint must be finite")
    if minimum > maximum:
        raise AirzoneWritePolicyError("Zone minimum temperature exceeds its maximum")
    if not minimum <= requested <= maximum:
        raise AirzoneWritePolicyError(
            f"Setpoint {requested:g} is outside the zone limits {minimum:g}–{maximum:g}"
        )


def validate_zone_setpoint_response(
    response: Any,
    system_id: int,
    zone_id: int,
) -> None:
    """Require the API to echo the target zone and setpoint in its HVAC response."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError("Airzone returned no JSON object for the setpoint write")

    errors = response.get("errors")
    if errors:
        raise AirzoneWritePolicyError(f"Airzone reported a write error: {errors}")

    data = response.get("data")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise AirzoneWritePolicyError("Airzone response does not contain HVAC data")

    zone_data = data[0]
    try:
        response_system_id = int(zone_data["systemID"])
        response_zone_id = int(zone_data["zoneID"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("Airzone response does not identify the updated zone") from err

    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError("Airzone response refers to a different zone")
    if "setpoint" not in zone_data:
        raise AirzoneWritePolicyError("Airzone response does not confirm the setpoint field")


def validate_zone_power_response(
    response: Any,
    system_id: int,
    zone_id: int,
    on: bool | int,
) -> None:
    """Require the API to confirm the requested power state for the target zone."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError("Airzone returned no JSON object for the power-state write")

    errors = response.get("errors")
    if errors:
        raise AirzoneWritePolicyError(f"Airzone reported a write error: {errors}")

    data = response.get("data")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise AirzoneWritePolicyError("Airzone response does not contain HVAC data")

    zone_data = data[0]
    try:
        response_system_id = int(zone_data["systemID"])
        response_zone_id = int(zone_data["zoneID"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("Airzone response does not identify the updated zone") from err

    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError("Airzone response refers to a different zone")
    try:
        response_on = int(zone_data["on"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("Airzone response does not confirm the on field") from err

    expected_on = int(on)
    if response_on != expected_on:
        raise AirzoneWritePolicyError(
            f"Airzone response confirms on={response_on}, expected on={expected_on}"
        )
