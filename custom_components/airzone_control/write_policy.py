"""Strict allow-list for experimental Airzone Local API writes."""

from __future__ import annotations

from math import isfinite
from typing import Any


_SETPOINT_KEYS = frozenset({"systemID", "zoneID", "setpoint"})
_POWER_KEYS = frozenset({"systemID", "zoneID", "on"})
_MODE_KEYS = frozenset({"systemID", "zoneID", "on", "mode"})
_SPEED_KEYS = frozenset({"systemID", "zoneID", "on", "speed"})
_SLEEP_KEYS = frozenset({"systemID", "zoneID", "on", "sleep"})
_ALLOWED_SLEEP_VALUES = frozenset({0, 30, 60, 90})
_ECO_ADAPT_VALUES = frozenset({"off", "manual", "a", "a_p", "a_pp"})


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

def build_zone_mode_payload(
    system_id: int,
    zone_id: int,
    mode: int,
) -> dict[str, int]:
    """Build a one-zone mode selection with power enabled."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")
    if isinstance(mode, bool) or not isinstance(mode, int) or mode not in (2, 3, 4, 5, 7):
        raise AirzoneWritePolicyError("mode must be a supported Airzone mode code")
    return {"systemID": system_id, "zoneID": zone_id, "on": 1, "mode": mode}


def validate_zone_mode_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
    allowed_modes: set[int] | frozenset[int],
) -> dict[str, int]:
    """Allow only an advertised mode for one zone, with on=1."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError("Only PUT /hvac is permitted for laboratory writes")
    if not isinstance(body, dict) or frozenset(body) != _MODE_KEYS:
        raise AirzoneWritePolicyError("Only systemID, zoneID, on and mode are permitted in a mode write")
    if isinstance(body["on"], bool):
        on_value = int(body["on"])
    elif isinstance(body["on"], int):
        on_value = body["on"]
    else:
        raise AirzoneWritePolicyError("on must be exactly 1 for a mode change")
    if on_value != 1:
        raise AirzoneWritePolicyError("A mode change must enable the zone with on=1")
    payload = build_zone_mode_payload(body["systemID"], body["zoneID"], body["mode"])
    if payload["mode"] not in allowed_modes:
        raise AirzoneWritePolicyError("The requested mode is not advertised as supported for this zone")
    return payload


def validate_zone_mode_response(
    response: Any,
    system_id: int,
    zone_id: int,
    mode: int,
) -> None:
    """Require Airzone to confirm the target zone, mode and enabled state."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError("Airzone returned no JSON object for the mode write")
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
        response_mode = int(zone_data["mode"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("Airzone response does not confirm the requested mode and power state") from err
    if response_on != 1 or response_mode != mode:
        raise AirzoneWritePolicyError(f"Airzone response confirms on={response_on}, mode={response_mode}; expected on=1, mode={mode}")

def allowed_zone_speeds(zone: dict[str, Any]) -> set[int]:
    """Mirror the zone speed options derived from Local API fields."""
    speed_values = zone.get("speed_values")
    if isinstance(speed_values, list) and speed_values:
        values: set[int] = set()
        for item in speed_values:
            try:
                values.add(int(item))
            except (TypeError, ValueError):
                continue
        return values

    try:
        count = int(zone.get("speeds", 0) or 0)
    except (TypeError, ValueError):
        count = 0
    if count > 0:
        try:
            current = int(zone.get("speed"))
        except (TypeError, ValueError):
            current = None
        include_auto = current == 0 or "speed_type" in zone
        start = 0 if include_auto else 1
        return set(range(start, count + 1))

    if "speed" in zone:
        try:
            return {int(zone.get("speed"))}
        except (TypeError, ValueError):
            return set()
    return set()


def build_zone_speed_payload(
    system_id: int,
    zone_id: int,
    speed: int,
    allowed_speeds: set[int] | frozenset[int],
) -> dict[str, int]:
    """Build a one-zone speed write restricted to values advertised by Airzone."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")
    if isinstance(speed, bool) or not isinstance(speed, int):
        raise AirzoneWritePolicyError("speed must be an integer")
    if speed not in allowed_speeds:
        raise AirzoneWritePolicyError("The requested speed is not advertised as supported for this zone")
    return {"systemID": system_id, "zoneID": zone_id, "on": 1, "speed": speed}


def validate_zone_speed_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
    allowed_speeds: set[int] | frozenset[int],
) -> dict[str, int]:
    """Allow only an advertised fan speed for one zone and force on=1."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError("Only PUT /hvac is permitted for laboratory writes")
    if not isinstance(body, dict) or frozenset(body) != _SPEED_KEYS:
        raise AirzoneWritePolicyError("Only systemID, zoneID, on and speed are permitted in a speed write")
    if isinstance(body["on"], bool):
        on_value = int(body["on"])
    elif isinstance(body["on"], int):
        on_value = body["on"]
    else:
        raise AirzoneWritePolicyError("A fan speed write must enable the zone with on=1")
    if on_value != 1:
        raise AirzoneWritePolicyError("A fan speed write must enable the zone with on=1")
    return build_zone_speed_payload(
        body["systemID"], body["zoneID"], body["speed"], allowed_speeds
    )


def build_zone_sleep_payload(
    system_id: int,
    zone_id: int,
    on: bool | int,
    sleep: int,
) -> dict[str, int]:
    """Build a one-zone Sleep write while preserving its current power state."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")

    if isinstance(on, bool):
        on_value = int(on)
    elif isinstance(on, int) and on in (0, 1):
        on_value = on
    else:
        raise AirzoneWritePolicyError("on must preserve the zone state (0 or 1)")

    if isinstance(sleep, bool) or not isinstance(sleep, int):
        raise AirzoneWritePolicyError("sleep must be an integer")
    if sleep not in _ALLOWED_SLEEP_VALUES:
        raise AirzoneWritePolicyError("sleep must be one of 0, 30, 60 or 90")

    return {"systemID": system_id, "zoneID": zone_id, "on": on_value, "sleep": sleep}


def validate_zone_sleep_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> dict[str, int]:
    """Allow only an exact one-zone Sleep write with the current on state."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError("Only PUT /hvac is permitted for laboratory writes")
    if not isinstance(body, dict) or frozenset(body) != _SLEEP_KEYS:
        raise AirzoneWritePolicyError(
            "Only systemID, zoneID, on and sleep are permitted in a Sleep write"
        )
    return build_zone_sleep_payload(
        body["systemID"], body["zoneID"], body["on"], body["sleep"]
    )


def validate_zone_sleep_response(
    response: Any,
    system_id: int,
    zone_id: int,
    on: int,
    sleep: int,
) -> None:
    """Require Airzone to confirm the same zone, unchanged power and Sleep value."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError("Airzone returned no JSON object for the Sleep write")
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
        response_on = int(zone_data["on"])
        response_sleep = int(zone_data["sleep"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError(
            "Airzone response does not confirm the zone, power and Sleep fields"
        ) from err
    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError("Airzone response refers to a different zone")
    if response_on != on or response_sleep != sleep:
        raise AirzoneWritePolicyError(
            f"Airzone response confirms on={response_on}, sleep={response_sleep}; "
            f"expected on={on}, sleep={sleep}"
        )


def validate_zone_speed_response(
    response: Any,
    system_id: int,
    zone_id: int,
    speed: int,
) -> None:
    """Require Airzone to confirm the target zone, enabled state and requested speed."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError("Airzone returned no JSON object for the speed write")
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
        response_on = int(zone_data["on"])
        response_speed = int(zone_data["speed"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError("Airzone response does not confirm the zone, power and speed fields") from err
    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError("Airzone response refers to a different zone")
    if response_on != 1 or response_speed != speed:
        raise AirzoneWritePolicyError(f"Airzone response confirms on={response_on}, speed={response_speed}; expected on=1, speed={speed}")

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

_STAGE_WRITE_TO_READ_FIELDS = {
    "heatstage": ("heatStage", "heatstage"),
    "coldstage": ("coldStage", "coldstage"),
}
_STAGE_ADVERTISED_FIELDS = {
    "heatstage": ("heatStages", "heatstages"),
    "coldstage": ("coldStages", "coldstages"),
}


def _first_zone_integer(zone: dict[str, Any], keys: tuple[str, ...]) -> int | None:
    """Read an integer field from the API's documented or legacy casing."""
    for key in keys:
        if key not in zone or zone[key] is None:
            continue
        value = zone[key]
        if isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    return None


def allowed_zone_stages(zone: dict[str, Any], stage_field: str) -> set[int]:
    """Return only the stage values advertised for this zone.

    Airzone's Local API manual uses lowercase `heatstages`/`coldstages`.
    Some WebServer payloads use the camel-case variants, so both forms are
    accepted. The numeric capability is the highest available stage.
    """
    advertised_fields = _STAGE_ADVERTISED_FIELDS.get(stage_field)
    if advertised_fields is None:
        return set()
    maximum = _first_zone_integer(zone, advertised_fields)
    if maximum not in (1, 2, 3):
        return set()
    return set(range(1, maximum + 1))


def build_zone_stage_payload(
    system_id: int,
    zone_id: int,
    stage_field: str,
    stage: int,
    allowed_stages: set[int] | frozenset[int],
) -> dict[str, int]:
    """Build a one-zone heating or cooling stage write."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")
    if stage_field not in _STAGE_WRITE_TO_READ_FIELDS:
        raise AirzoneWritePolicyError("Only heatstage or coldstage may be written")
    if isinstance(stage, bool) or not isinstance(stage, int) or stage not in (1, 2, 3):
        raise AirzoneWritePolicyError("stage must be 1 (Air), 2 (Radiant) or 3 (Combined)")
    if stage not in allowed_stages:
        raise AirzoneWritePolicyError("The requested stage is not advertised as available for this zone")
    return {"systemID": system_id, "zoneID": zone_id, stage_field: stage}


def validate_zone_stage_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
    stage_field: str,
    allowed_stages: set[int] | frozenset[int],
) -> dict[str, int]:
    """Allow only an exact one-zone heatstage or coldstage PUT."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError("Only PUT /hvac is permitted for laboratory stage writes")
    if stage_field not in _STAGE_WRITE_TO_READ_FIELDS:
        raise AirzoneWritePolicyError("Only heatstage or coldstage may be written")
    expected_keys = frozenset({"systemID", "zoneID", stage_field})
    if not isinstance(body, dict) or frozenset(body) != expected_keys:
        raise AirzoneWritePolicyError(
            f"Only systemID, zoneID and {stage_field} are permitted in a stage write"
        )
    return build_zone_stage_payload(
        body["systemID"], body["zoneID"], stage_field, body[stage_field], allowed_stages
    )


def validate_zone_stage_write_response(response: Any) -> None:
    """Check the immediate HTTP 200 response for an explicit Airzone error.

    The Local API manual says a successful PUT returns the system parameters;
    it does not guarantee that the selected zone's full `on` and stage fields
    are included in a fixed `data[0]` object. The coordinator therefore
    verifies the actual state using a fresh HVAC POST after this acknowledgement.
    """
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError("Airzone returned no JSON object for the stage write")
    errors = response.get("errors")
    if errors:
        raise AirzoneWritePolicyError(f"Airzone reported a write error: {errors}")


def validate_zone_stage_response(
    zone_data: Any,
    system_id: int,
    zone_id: int,
    stage_field: str,
    stage: int,
    expected_on: int,
) -> None:
    """Verify a fresh HVAC readback for the target zone, stage and power state."""
    read_fields = _STAGE_WRITE_TO_READ_FIELDS.get(stage_field)
    if read_fields is None:
        raise AirzoneWritePolicyError("Unknown stage response field")
    if expected_on not in (0, 1):
        raise AirzoneWritePolicyError("The previous zone power state is invalid")
    if not isinstance(zone_data, dict):
        raise AirzoneWritePolicyError("The HVAC readback does not contain a zone object")
    try:
        response_system_id = int(zone_data["systemID"])
        response_zone_id = int(zone_data["zoneID"])
        response_on = int(zone_data["on"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError(
            "The HVAC readback does not identify the zone or confirm its power state"
        ) from err
    response_stage = _first_zone_integer(zone_data, read_fields)
    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError("The HVAC readback refers to a different zone")
    if response_on != expected_on:
        raise AirzoneWritePolicyError(
            f"The HVAC readback changed on from {expected_on} to {response_on}"
        )
    if response_stage != stage:
        raise AirzoneWritePolicyError(
            f"The HVAC readback confirms {stage_field}={response_stage}; expected {stage}"
        )


def build_zone_eco_adapt_payload(
    system_id: int,
    zone_id: int,
    eco_adapt: str,
) -> dict[str, int | str]:
    """Build an exact one-zone Eco-Adapt write without touching power or mode."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")
    if not isinstance(eco_adapt, str):
        raise AirzoneWritePolicyError("eco_adapt must be a supported string value")
    value = eco_adapt.strip().lower()
    if value not in _ECO_ADAPT_VALUES:
        raise AirzoneWritePolicyError(
            "eco_adapt must be off, manual, a, a_p or a_pp"
        )
    return {"systemID": system_id, "zoneID": zone_id, "eco_adapt": value}


def validate_zone_eco_adapt_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> dict[str, int | str]:
    """Allow only an exact Eco-Adapt PUT for one zone."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError(
            "Only PUT /hvac is permitted for laboratory writes"
        )
    expected_keys = frozenset({"systemID", "zoneID", "eco_adapt"})
    if not isinstance(body, dict) or frozenset(body) != expected_keys:
        raise AirzoneWritePolicyError(
            "Only systemID, zoneID and eco_adapt are permitted in an Eco-Adapt write"
        )
    return build_zone_eco_adapt_payload(
        body["systemID"], body["zoneID"], body["eco_adapt"]
    )


def validate_zone_eco_adapt_write_response(response: Any) -> None:
    """Check the immediate PUT acknowledgement for an explicit Airzone error."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError(
            "Airzone returned no JSON object for the Eco-Adapt write"
        )
    errors = response.get("errors")
    if errors:
        raise AirzoneWritePolicyError(
            f"Airzone reported an Eco-Adapt write error: {errors}"
        )


def validate_zone_eco_adapt_response(
    zone_data: Any,
    system_id: int,
    zone_id: int,
    eco_adapt: str,
    expected_on: int,
) -> None:
    """Verify Eco-Adapt and unchanged power through a fresh HVAC readback."""
    if expected_on not in (0, 1):
        raise AirzoneWritePolicyError("The previous zone power state is invalid")
    if not isinstance(zone_data, dict):
        raise AirzoneWritePolicyError(
            "The HVAC readback does not contain a zone object"
        )
    try:
        response_system_id = int(zone_data["systemID"])
        response_zone_id = int(zone_data["zoneID"])
        response_on = int(zone_data["on"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError(
            "The HVAC readback does not identify the zone or confirm its power state"
        ) from err
    response_eco_adapt = zone_data.get("eco_adapt")
    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError(
            "The HVAC readback refers to a different zone"
        )
    if response_on != expected_on:
        raise AirzoneWritePolicyError(
            f"The HVAC readback changed on from {expected_on} to {response_on}"
        )
    if not isinstance(response_eco_adapt, str):
        raise AirzoneWritePolicyError(
            "The HVAC readback does not contain the eco_adapt value"
        )
    response_value = response_eco_adapt.strip().lower()
    expected_value = eco_adapt.strip().lower()
    if response_value != expected_value:
        raise AirzoneWritePolicyError(
            f"The HVAC readback confirms eco_adapt={response_value}; expected {expected_value}"
        )


def build_zone_antifreeze_payload(
    system_id: int,
    zone_id: int,
    antifreeze: bool | int,
) -> dict[str, int]:
    """Build a one-zone Antifreeze write without touching power or HVAC mode."""
    if isinstance(system_id, bool) or not isinstance(system_id, int) or system_id <= 0:
        raise AirzoneWritePolicyError("systemID must be a positive integer")
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise AirzoneWritePolicyError("zoneID must be a positive integer")

    if isinstance(antifreeze, bool):
        value = int(antifreeze)
    elif isinstance(antifreeze, int) and antifreeze in (0, 1):
        value = antifreeze
    else:
        raise AirzoneWritePolicyError("antifreeze must be exactly 0 or 1")

    return {"systemID": system_id, "zoneID": zone_id, "antifreeze": value}


def validate_zone_antifreeze_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> dict[str, int]:
    """Allow only an exact Antifreeze PUT for one zone."""
    if method.upper() != "PUT" or path != "/hvac":
        raise AirzoneWritePolicyError(
            "Only PUT /hvac is permitted for laboratory writes"
        )
    expected_keys = frozenset({"systemID", "zoneID", "antifreeze"})
    if not isinstance(body, dict) or frozenset(body) != expected_keys:
        raise AirzoneWritePolicyError(
            "Only systemID, zoneID and antifreeze are permitted in an Antifreeze write"
        )
    return build_zone_antifreeze_payload(
        body["systemID"], body["zoneID"], body["antifreeze"]
    )


def validate_zone_antifreeze_write_response(response: Any) -> None:
    """Check the immediate PUT acknowledgement for an explicit Airzone error."""
    if not isinstance(response, dict):
        raise AirzoneWritePolicyError(
            "Airzone returned no JSON object for the Antifreeze write"
        )
    errors = response.get("errors")
    if errors:
        raise AirzoneWritePolicyError(
            f"Airzone reported an Antifreeze write error: {errors}"
        )


def validate_zone_antifreeze_response(
    zone_data: Any,
    system_id: int,
    zone_id: int,
    antifreeze: int,
    expected_on: int,
) -> None:
    """Verify Antifreeze and unchanged power through a fresh HVAC readback."""
    if expected_on not in (0, 1):
        raise AirzoneWritePolicyError("The previous zone power state is invalid")
    if antifreeze not in (0, 1):
        raise AirzoneWritePolicyError("The requested Antifreeze state is invalid")
    if not isinstance(zone_data, dict):
        raise AirzoneWritePolicyError(
            "The HVAC readback does not contain a zone object"
        )
    try:
        response_system_id = int(zone_data["systemID"])
        response_zone_id = int(zone_data["zoneID"])
        response_on = int(zone_data["on"])
        response_antifreeze = int(zone_data["antifreeze"])
    except (KeyError, TypeError, ValueError) as err:
        raise AirzoneWritePolicyError(
            "The HVAC readback does not identify the zone or confirm Antifreeze and power"
        ) from err

    if response_system_id != system_id or response_zone_id != zone_id:
        raise AirzoneWritePolicyError(
            "The HVAC readback refers to a different zone"
        )
    if response_on != expected_on:
        raise AirzoneWritePolicyError(
            f"The HVAC readback changed on from {expected_on} to {response_on}"
        )
    if response_antifreeze not in (0, 1):
        raise AirzoneWritePolicyError(
            "The HVAC readback returned an invalid Antifreeze state"
        )
    if response_antifreeze != antifreeze:
        raise AirzoneWritePolicyError(
            f"The HVAC readback confirms antifreeze={response_antifreeze}; expected {antifreeze}"
        )
