from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Any, Tuple, Optional
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN,
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    MIN_LOCAL_SCAN_INTERVAL,
    MAX_LOCAL_SCAN_INTERVAL,
)
from .airzone_http import AirzoneHttpClient, AirzoneHttpError
from .hvac_command_lock import (
    build_zone_readback_payload,
    hvac_readback_matches,
    merge_hvac_zone_snapshot,
    preserve_off_zone_setpoints,
    periodic_refresh_overlapped_command,
    serialize_hvac_command,
)
from .api_modes import (
    allowed_hvac_modes_for_zone,
    power_control_hvac_mode_for_zone,
    HVAC_TO_API_MODE,
)
from .write_policy import allowed_zone_speeds, allowed_zone_stages
from .write_policy import (
    AirzoneWritePolicyError,
    build_zone_setpoint_payload,
    build_zone_power_payload,
    build_zone_mode_payload,
    validate_zone_setpoint_request,
    validate_zone_power_request,
    validate_zone_mode_request,
    validate_zone_speed_request,
    validate_zone_setpoint_limits,
    validate_zone_setpoint_response,
    validate_zone_power_response,
    validate_zone_mode_response,
    validate_zone_speed_response,
    validate_zone_sleep_request,
    validate_zone_sleep_response,
    validate_zone_stage_request,
    validate_zone_stage_write_response,
    validate_zone_stage_response,
    validate_zone_eco_adapt_request,
    validate_zone_eco_adapt_write_response,
    validate_zone_eco_adapt_response,
    validate_zone_ionization_request,
    validate_zone_ionization_write_response,
    validate_zone_ionization_response,
)

_LOGGER = logging.getLogger(__name__)

# Prefijos candidatos vistos en firmwares reales
CANDIDATE_PREFIXES: list[str] = ["", "/api/v1", "/airzone/local/api/v1", "/lapi/v1"]
INTEGRATION_DRIVER = "homeassistant"


class AirzoneData(dict[tuple[int, int], dict]):
    """Zone map whose equality also accounts for auxiliary coordinator data."""

    def __init__(
        self,
        zones: dict[tuple[int, int], dict],
        comparison_data: tuple[Any, ...],
    ) -> None:
        super().__init__(zones)
        self._comparison_data = comparison_data

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, AirzoneData):
            return False
        return dict.__eq__(self, other) and (
            self._comparison_data == other._comparison_data
        )

    def __ne__(self, other: object) -> bool:
        return not self == other


class AirzoneCoordinator(DataUpdateCoordinator[dict[Tuple[int,int], dict]]):
    """Coordinador de datos para Airzone Local API (1.76+ → 1.78)."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        scan_interval: int = DEFAULT_SCAN_INTERVAL,
        api_prefix: str | None = None,
        verify_ssl: bool = True,
        register_integration_driver: bool = False,
    ) -> None:
        self._host = host.strip()
        self._port = int(port or DEFAULT_PORT)
        self._https_port = 3443
        # Perfil experimental fijo: API Local v1 sobre HTTP/3000, sin autodetección.
        self._prefix = '/api/v1'
        self._prefer_https: Optional[bool] = False
        self._verify_ssl = bool(verify_ssl)  # Se conserva por compatibilidad de configuración.
        self._register_integration_driver = False
        self._http_client = AirzoneHttpClient()
        self._request_lock = asyncio.Lock()
        self._data_refresh_lock = asyncio.Lock()
        self._hvac_command_lock = asyncio.Lock()
        self._hvac_command_generation = 0
        self._pending_hvac_commands = 0
        self._request_number = 0
        requested_scan_seconds = int(scan_interval or DEFAULT_SCAN_INTERVAL)
        if self._host == "cloud":
            scan_seconds = max(30, requested_scan_seconds)
        else:
            scan_seconds = min(
                MAX_LOCAL_SCAN_INTERVAL,
                max(MIN_LOCAL_SCAN_INTERVAL, requested_scan_seconds),
            )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_seconds),
            config_entry=config_entry,
            always_update=False,
        )

        # Caches de datos normalizados
        self.webserver: dict | None = None
        self.systems: dict[int, dict] = {}
        self.iaqs: dict[tuple[int, int], dict] = {}
        self.iaq_fallback: dict[int, dict] = {}
        # Last raw IAQ response per system, retained for support diagnostics.
        self.iaq_request_diagnostics: dict[str, dict] = {}
        self.zone_profiles: dict[tuple[int, int], dict] = {}
        self.system_profiles: dict[int, dict] = {}

        # Diagnóstico
        self.transport_hvac: str | None = None
        self.transport_iaq: str | None = None
        self.transport_webserver: str | None = None
        self.transport_scheme: str | None = None  # "http" o "https"
        self.iaq_update_success = True
        self.webserver_update_success = True

        # Control "seguir global"
        self._follow_master_enabled: set[int] = set()
        self._follow_master_tasks: dict[int, asyncio.Task] = {}

        # API version y WS info
        self.version: str | None = None
        self.driver: str | None = None
        self._integration_checked = False
        self._update_count = 0
        self._metadata_refresh_every = max(1, 60 // scan_seconds)

        # Recuperación ante lecturas vacías/intermitentes
        self._hvac_empty_reads = 0
        self._iaq_empty_reads = 0

        # Compatibilidad entre varias entradas (p. ej. Local + Cloud simultáneas)
        self.connection_type = "local"
        self.uid_scope = "local"
        self.read_only = True
        self.allow_zone_setpoint_writes = True

    # ---------------- HTTP Local API conservador ----------------
    def scoped_unique_id(self, legacy_unique_id: str) -> str:
        """Devuelve un unique_id estable, preservando los IDs locales actuales."""
        if self.connection_type == "local":
            return legacy_unique_id
        return f"{legacy_unique_id}_{self.uid_scope}"

    def scoped_device_identifier(self, legacy_identifier: str) -> str:
        """Devuelve un identificador de dispositivo estable para evitar colisiones."""
        if self.connection_type == "local":
            return legacy_identifier
        return f"{self.uid_scope}::{legacy_identifier}"

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        body: dict | None = None,
        timeout: int = 10,
    ) -> dict | list | None:
        """Allow fixed HVAC polling, scoped read-only IAQ POST/GET and strict zone writes."""
        method = method.upper()
        request_path = f"{self._prefix}{path}"
        request_body: dict[str, Any] | None = None

        if method == "GET":
            if (
                path != "/iaq"
                or not isinstance(params, dict)
                or frozenset(params) != frozenset({"systemid", "iaqsensorid"})
                or body is not None
            ):
                raise HomeAssistantError(
                    "Only read-only GET /iaq with systemid and iaqsensorid is permitted"
                )
            try:
                system_id = int(params["systemid"])
                iaq_sensor_id = int(params["iaqsensorid"])
            except (TypeError, ValueError) as err:
                raise HomeAssistantError("IAQ query identifiers must be integers") from err
            if (
                isinstance(params["systemid"], bool)
                or isinstance(params["iaqsensorid"], bool)
                or system_id <= 0
                or iaq_sensor_id <= 0
            ):
                raise HomeAssistantError("IAQ query identifiers must be positive integers")
            request_path = (
                f"{request_path}?systemid={system_id}&iaqsensorid={iaq_sensor_id}"
            )
        elif params:
            raise HomeAssistantError(
                "Query parameters are permitted only for the restricted IAQ read"
            )
        elif method == "POST":
            if path == "/hvac" and body == {"systemID": 0, "zoneID": 0}:
                request_body = body
            elif (
                path == "/hvac"
                and isinstance(body, dict)
                and frozenset(body) == frozenset({"systemID", "zoneID"})
            ):
                try:
                    request_body = build_zone_readback_payload(
                        body["systemID"], body["zoneID"]
                    )
                except ValueError as err:
                    raise HomeAssistantError(str(err)) from err
            elif (
                path == "/iaq"
                and isinstance(body, dict)
                and frozenset(body) == frozenset({"systemID", "iaqsensorID"})
            ):
                try:
                    system_id = int(body["systemID"])
                    iaq_sensor_id = int(body["iaqsensorID"])
                except (TypeError, ValueError) as err:
                    raise HomeAssistantError(
                        "IAQ POST identifiers must be integers"
                    ) from err
                if (
                    isinstance(body["systemID"], bool)
                    or isinstance(body["iaqsensorID"], bool)
                    or system_id <= 0
                    or iaq_sensor_id < 0
                ):
                    raise HomeAssistantError(
                        "IAQ POST requires a positive systemID and a non-negative iaqsensorID; global 0/0 polling is disabled"
                    )
                request_body = {
                    "systemID": system_id,
                    "iaqsensorID": iaq_sensor_id,
                }
            else:
                raise HomeAssistantError(
                    "Only the all-zones HVAC poll, a positive-ID one-zone HVAC read, and positive per-sensor IAQ reads are permitted"
                )
        elif method == "PUT":
            try:
                if isinstance(body, dict) and frozenset(body) == frozenset({"systemID", "zoneID", "setpoint"}):
                    request_body = validate_zone_setpoint_request(method, path, body)
                    write_type = "setpoint"
                elif isinstance(body, dict) and frozenset(body) == frozenset({"systemID", "zoneID", "on"}):
                    request_body = validate_zone_power_request(method, path, body)
                    write_type = "power"
                elif isinstance(body, dict) and frozenset(body) == frozenset({"systemID", "zoneID", "on", "mode"}):
                    system_candidate = body.get("systemID")
                    zone_candidate = body.get("zoneID")
                    try:
                        candidate_zone = self.get_zone(int(system_candidate), int(zone_candidate))
                    except (TypeError, ValueError):
                        candidate_zone = None
                    if candidate_zone is None:
                        raise AirzoneWritePolicyError("The requested Airzone zone is not present in the last HVAC read")
                    allowed_codes = {
                        code
                        for hvac_mode, code in HVAC_TO_API_MODE.items()
                        if hvac_mode in allowed_hvac_modes_for_zone(candidate_zone)
                    }
                    request_body = validate_zone_mode_request(method, path, body, allowed_codes)
                    write_type = "mode"
                elif isinstance(body, dict) and frozenset(body) == frozenset({"systemID", "zoneID", "on", "sleep"}):
                    system_candidate = body.get("systemID")
                    zone_candidate = body.get("zoneID")
                    try:
                        candidate_zone = self.get_zone(int(system_candidate), int(zone_candidate))
                    except (TypeError, ValueError):
                        candidate_zone = None
                    if candidate_zone is None:
                        raise AirzoneWritePolicyError("The requested Airzone zone is not present in the last HVAC read")
                    try:
                        current_on = int(candidate_zone.get("on"))
                        requested_on = int(body.get("on"))
                    except (TypeError, ValueError):
                        raise AirzoneWritePolicyError("Sleep write requires the current zone on state")
                    if current_on not in (0, 1) or requested_on != current_on:
                        raise AirzoneWritePolicyError("Sleep write must preserve the zone's current on state")
                    request_body = validate_zone_sleep_request(method, path, body)
                    write_type = "sleep"
                elif isinstance(body, dict) and frozenset(body) == frozenset({"systemID", "zoneID", "on", "speed"}):
                    system_candidate = body.get("systemID")
                    zone_candidate = body.get("zoneID")
                    try:
                        candidate_zone = self.get_zone(int(system_candidate), int(zone_candidate))
                    except (TypeError, ValueError):
                        candidate_zone = None
                    if candidate_zone is None:
                        raise AirzoneWritePolicyError("The requested Airzone zone is not present in the last HVAC read")
                    request_body = validate_zone_speed_request(
                        method, path, body, allowed_zone_speeds(candidate_zone)
                    )
                    write_type = "speed"
                elif isinstance(body, dict) and (
                    frozenset(body) == frozenset({"systemID", "zoneID", "heatstage"})
                    or frozenset(body) == frozenset({"systemID", "zoneID", "coldstage"})
                ):
                    stage_field = "heatstage" if "heatstage" in body else "coldstage"
                    system_candidate = body.get("systemID")
                    zone_candidate = body.get("zoneID")
                    try:
                        candidate_zone = self.get_zone(int(system_candidate), int(zone_candidate))
                    except (TypeError, ValueError):
                        candidate_zone = None
                    if candidate_zone is None:
                        raise AirzoneWritePolicyError("The requested Airzone zone is not present in the last HVAC read")
                    request_body = validate_zone_stage_request(
                        method,
                        path,
                        body,
                        stage_field,
                        allowed_zone_stages(candidate_zone, stage_field),
                    )
                    write_type = stage_field
                elif isinstance(body, dict) and frozenset(body) == frozenset({"systemID", "zoneID", "eco_adapt"}):
                    system_candidate = body.get("systemID")
                    zone_candidate = body.get("zoneID")
                    try:
                        candidate_zone = self.get_zone(int(system_candidate), int(zone_candidate))
                    except (TypeError, ValueError):
                        candidate_zone = None
                    if candidate_zone is None:
                        raise AirzoneWritePolicyError("The requested Airzone zone is not present in the last HVAC read")
                    if "eco_adapt" not in candidate_zone:
                        raise AirzoneWritePolicyError("The requested zone does not expose Eco-Adapt")
                    try:
                        current_on = int(candidate_zone.get("on"))
                    except (TypeError, ValueError):
                        raise AirzoneWritePolicyError("Eco-Adapt write requires the current zone power state")
                    if current_on not in (0, 1):
                        raise AirzoneWritePolicyError("Eco-Adapt write requires a valid current zone power state")
                    request_body = validate_zone_eco_adapt_request(method, path, body)
                    write_type = "eco_adapt"
                else:
                    raise AirzoneWritePolicyError(
                        "Only one-zone setpoint, power, advertised mode, speed, Sleep, heating/cooling stage or Eco-Adapt writes are permitted"
                    )
            except AirzoneWritePolicyError as err:
                raise HomeAssistantError(str(err)) from err

            system_id = int(request_body["systemID"])
            zone_id = int(request_body["zoneID"])
            zone = self.get_zone(system_id, zone_id)
            if zone is None:
                raise HomeAssistantError("The requested Airzone zone is not present in the last HVAC read")

            if write_type == "setpoint":
                try:
                    validate_zone_setpoint_limits(zone, float(request_body["setpoint"]))
                except AirzoneWritePolicyError as err:
                    raise HomeAssistantError(str(err)) from err
        else:
            raise HomeAssistantError(
                "The laboratory profile permits only the fixed HVAC poll, restricted positive-ID IAQ GET/POST reads, and strictly limited one-zone PUTs"
            )

        self._request_number += 1
        request_number = self._request_number
        started = time.monotonic()

        is_hvac_write = method == "PUT" and path == "/hvac"
        if is_hvac_write:
            self._pending_hvac_commands += 1
        try:
            async with self._request_lock:
                try:
                    payload = await self._http_client.request_json(
                        method,
                        self._host,
                        self._port,
                        request_path,
                        request_body,
                        timeout=timeout,
                    )
                except AirzoneHttpError as err:
                    elapsed = time.monotonic() - started
                    log_failure = _LOGGER.debug if method == "GET" else _LOGGER.warning
                    log_failure(
                        "Airzone lab request #%s %s %s failed after %.3fs: %s",
                        request_number,
                        method,
                        path,
                        elapsed,
                        err,
                    )
                    if method == "PUT":
                        raise HomeAssistantError(f"Airzone write failed: {err}") from err
                    return None
        finally:
            if is_hvac_write:
                self._pending_hvac_commands = max(0, self._pending_hvac_commands - 1)

        elapsed = time.monotonic() - started
        self.transport_scheme = "http"
        _LOGGER.debug(
            "Airzone lab request #%s %s %s completed in %.3fs",
            request_number,
            method,
            path,
            elapsed,
        )
        if (
            path == "/hvac"
            and method in ("PUT", "POST")
            and request_body != {"systemID": 0, "zoneID": 0}
        ):
            response_zones = self._extract_zone_list(payload)
            response_summary = [
                {
                    key: zone[key]
                    for key in (
                        "systemID",
                        "zoneID",
                        "on",
                        "setpoint",
                        "heatsetpoint",
                        "coolsetpoint",
                        "mode",
                        "speed",
                        "heatstage",
                        "coldstage",
                        "eco_adapt",
                        "aq_mode",
                        "sleep",
                    )
                    if key in zone
                }
                for zone in response_zones
            ]
            _LOGGER.debug(
                "Airzone HVAC transaction #%s %s request=%s response=%s",
                request_number,
                method,
                request_body,
                response_summary,
            )
        return payload

    async def _get_json(self, path: str, params: dict | None = None) -> dict | list | None:
        return await self._request_json("GET", path, params=params)

    async def _post_json(self, path: str, body: dict) -> dict | list | None:
        return await self._request_json("POST", path, body=body)

    async def _put_json(self, path: str, body: dict) -> dict | list | None:
        return await self._request_json("PUT", path, body=body)

    # ---------------- Normalizadores ----------------

    @staticmethod
    def _normalize_zone(z: dict) -> dict:
        out = dict(z)

        # Unificar ventana abierta: open_window (1.78) | window_external_source (≤1.77)
        val = None
        if "open_window" in out:
            try:
                val = int(out.get("open_window")) or 0
            except Exception:
                val = 0
        elif "window_external_source" in out:
            try:
                val = int(out.get("window_external_source")) or 0
            except Exception:
                val = 0
        if val is not None:
            out["open_window"] = val
            out["window_external_source"] = val

        # Airzone Local API documents lowercase stage keys. Keep canonical
        # camel-case aliases as well because older WebServer payloads may use them.
        for canonical, documented in (
            ("heatStage", "heatstage"),
            ("coldStage", "coldstage"),
            ("heatStages", "heatstages"),
            ("coldStages", "coldstages"),
        ):
            if canonical not in out and documented in out:
                out[canonical] = out[documented]
            if documented not in out and canonical in out:
                out[documented] = out[canonical]

        # Tipos numéricos más usados
        for key in (
            "systemID",
            "zoneID",
            "on",
            "mode",
            "speed",
            "speeds",
            "heatStage",
            "coldStage",
            "heatStages",
            "coldStages",
            "heatstage",
            "coldstage",
            "heatstages",
            "coldstages",
            "units",
            "master_zoneID",
            "sleep",
            "double_sp",
            "battery_low",
            "battery",
            "coverage",
            "aq_quality",
            "antifreeze",
            "slats_vertical",
            "slats_horizontal",
            "slats_vswing",
            "slats_hswing",
            "heatangle",
            "coldangle",
            "erv_mode",
        ):
            if key in out:
                try:
                    out[key] = int(out[key])
                except Exception:
                    pass

        # speed_values como lista de int única y ordenada
        if isinstance(out.get("speed_values"), list):
            try:
                sv = sorted({int(x) for x in out["speed_values"]})
                out["speed_values"] = sv
            except Exception:
                pass

        return out

    @staticmethod
    def _normalize_system(s: dict) -> dict:
        out = dict(s)
        for key in (
            "systemID",
            "system_type",
            "system_technology",
            "num_airqsensors",
            "mc_connected",
            "energy_consump",
            "energy_produced",
            "power_gen_heat",
            "consumption_ue",
            "acs_power",
            "erv_mode",
        ):
            if key in out:
                try:
                    out[key] = int(out[key])
                except Exception:
                    pass
        return out

    @staticmethod
    def _extract_zone_list(payload: Any) -> list[dict]:
        if not isinstance(payload, dict):
            return []
        data = payload.get("data")
        if isinstance(data, dict):
            data = [data]
        if isinstance(data, list):
            out: list[dict] = []
            for x in data:
                if isinstance(x, dict):
                    out.append(AirzoneCoordinator._normalize_zone(x))
            return out
        # formato por sistemas
        systems = payload.get("systems")
        items: list[dict] = []
        if isinstance(systems, list):
            for s in systems:
                dl = s.get("data")
                if isinstance(dl, list):
                    for x in dl:
                        if isinstance(x, dict):
                            items.append(AirzoneCoordinator._normalize_zone(x))
                elif isinstance(dl, dict):
                    items.append(AirzoneCoordinator._normalize_zone(dl))
        return items

    @staticmethod
    def _extract_iaq_list(payload: Any) -> list[dict]:
        """Extract IAQ records from list, data-wrapped, systems-wrapped or direct responses."""
        items: list[dict] = []
        value_keys = (
            "iaq_index",
            "iaq_index_text",
            "iaq_text",
            "iaq_score",
            "iaq_home",
            "iaq_domestic",
            "iaq_home_text",
            "iaq_domestic_text",
            "iaq_mode_vent",
            "aqi_pm_category",
            "aqi_pm_cat",
            "aqi_pm_partial",
            "air_quality_text",
            "iaq_quality_text",
            "co2_value",
            "tvoc_value",
            "pm2_5_value",
            "pm25_value",
            "pm10_value",
            "pressure_value",
            "abs_humidity_gm3",
            "humidity_abs_gm3",
            "humidex_master",
            "humidex_master_pct",
        )

        def _norm(value: Any) -> dict | None:
            if not isinstance(value, dict):
                return None
            item = dict(value)
            if "airqsensorID" in item and "iaqsensorID" not in item:
                item["iaqsensorID"] = item.pop("airqsensorID")
            for key in ("systemID", "iaqsensorID", "iaq_mode_vent"):
                if key in item:
                    try:
                        item[key] = int(item[key])
                    except (TypeError, ValueError):
                        pass
            return item

        def _append(value: Any) -> None:
            item = _norm(value)
            if item is not None:
                items.append(item)

        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, list):
                for value in data:
                    _append(value)
            elif isinstance(data, dict):
                _append(data)
            elif isinstance(payload.get("systems"), list):
                for system in payload["systems"]:
                    if not isinstance(system, dict):
                        continue
                    data = system.get("data")
                    if isinstance(data, list):
                        for value in data:
                            _append(value)
                    elif isinstance(data, dict):
                        _append(data)
            elif any(key in payload for key in value_keys):
                # Some Local API responses return the IAQ record directly instead of
                # wrapping it in a "data" property.
                _append(payload)
        elif isinstance(payload, list):
            for value in payload:
                _append(value)

        return items

    @classmethod
    def _extract_system_list(cls, payload: Any) -> list[dict]:
        if not isinstance(payload, dict):
            return []

        items: list[dict] = []
        systems = payload.get("systems")
        if not isinstance(systems, list):
            return items

        for entry in systems:
            if not isinstance(entry, dict):
                continue

            system = {k: v for k, v in entry.items() if k not in ("data", "zones")}
            sid = system.get("systemID")
            if sid is None:
                data = entry.get("data")
                if isinstance(data, list) and data:
                    sid = data[0].get("systemID")
                elif isinstance(data, dict):
                    sid = data.get("systemID")
                zones = entry.get("zones")
                if sid is None and isinstance(zones, list) and zones:
                    sid = zones[0].get("systemID")

            if sid is None:
                continue

            try:
                system["systemID"] = int(sid)
            except Exception:
                continue

            items.append(cls._normalize_system(system))

        return items

    @staticmethod
    def _derive_systems_from_zones(zones: list[dict]) -> dict[int, dict]:
        systems: dict[int, dict] = {}
        zone_system_keys = (
            "system_firmware",
            "system_type",
            "system_technology",
            "manufacturer",
            "num_airqsensors",
            "mc_connected",
            "energy_consump",
            "energy_produced",
            "power_gen_heat",
            "consumption_ue",
            "acs_power",
            "erv_mode",
        )

        for zone in zones:
            try:
                sid = int(zone.get("systemID"))
            except Exception:
                continue

            system = systems.setdefault(sid, {"systemID": sid})
            for key in zone_system_keys:
                if key in zone and key not in system:
                    system[key] = zone.get(key)

        return systems

    @staticmethod
    def _extract_value(payload: Any, keys: tuple[str, ...]) -> Any:
        if isinstance(payload, dict):
            for key in keys:
                if key in payload and payload.get(key) not in (None, ""):
                    return payload.get(key)

            data = payload.get("data")
            if isinstance(data, dict):
                value = AirzoneCoordinator._extract_value(data, keys)
                if value not in (None, ""):
                    return value

            if isinstance(data, list):
                for item in data:
                    value = AirzoneCoordinator._extract_value(item, keys)
                    if value not in (None, ""):
                        return value

        elif isinstance(payload, list):
            for item in payload:
                value = AirzoneCoordinator._extract_value(item, keys)
                if value not in (None, ""):
                    return value

        return None

    @classmethod
    def _extract_version(cls, payload: Any) -> str | None:
        value = cls._extract_value(
            payload,
            (
                "version",
                "api_ver",
                "ws_firmware",
                "firmware",
                "app_version",
                "localapi_version",
            ),
        )
        if value in (None, ""):
            return None
        return str(value)

    @classmethod
    def _extract_driver(cls, payload: Any) -> str | None:
        value = cls._extract_value(payload, ("driver",))
        if value in (None, ""):
            return None
        return str(value)

    # ---------------- Perfiles/capacidades ----------------

    @staticmethod
    def _determine_zone_profile(z: dict) -> dict:
        caps: list[str] = []
        if z.get("double_sp") or ("heatsetpoint" in z or "coolsetpoint" in z):
            caps.append("double_sp")
        if "setpoint" in z:
            caps.append("setpoint")
        if "modes" in z:
            caps.append("modes")
        if z.get("speeds", 0) or z.get("speed_values"):
            caps.append("speeds")
        if any(k in z for k in ("slats_vertical","slats_horizontal","slats_vswing","slats_hswing")):
            caps.append("slats")
        for k in ("air_demand","cold_demand","heat_demand","floor_demand","open_window","antifreeze","eco_adapt"):
            if k in z:
                caps.append(k)
        if "humidity" in z:
            caps.append("humidity")

        if "double_sp" in caps:
            profile = "Zona doble setpoint"
        elif "setpoint" in caps and "slats" in caps:
            profile = "Zona setpoint único (+slats)"
        elif "setpoint" in caps:
            profile = "Zona setpoint único"
        elif "modes" in caps:
            profile = "Zona con modos"
        else:
            profile = "Zona básica"

        return {
            "profile": profile,
            "capabilities": caps,
        }

    def _determine_system_profile(
        self,
        system_id: int,
        zone_data: dict[tuple[int, int], dict] | None = None,
    ) -> dict:
        source = self.data if zone_data is None else zone_data
        zones = [
            zone
            for (sid, _zid), zone in (source or {}).items()
            if sid == int(system_id)
        ]
        caps: list[str] = []
        if any("humidity" in (self._determine_zone_profile(z).get("capabilities") or []) for z in zones):
            caps.append("humidity")
        return {
            "profile": "Sistema",
            "capabilities": caps,
        }

    # ---------------- Mapa de datos ----------------

    @staticmethod
    def _map_zones(zlist: list[dict]) -> dict[tuple[int,int], dict]:
        out: dict[tuple[int,int], dict] = {}
        for z in zlist:
            try:
                sid = int(z.get("systemID"))
                zid = int(z.get("zoneID"))
                out[(sid, zid)] = z
            except Exception:
                continue
        return out

    # ---------------- API públicas de lectura ----------------

    def zones_of_system(self, system_id: int) -> list[dict]:
        return [z for (sid, _zid), z in (self.data or {}).items() if sid == int(system_id)]

    def get_zone(self, system_id: int, zone_id: int) -> dict | None:
        return (self.data or {}).get((int(system_id), int(zone_id)))

    def get_iaq(self, system_id: int, iaq_id: int) -> dict | None:
        return self.iaqs.get((int(system_id), int(iaq_id)))

    def get_system(self, system_id: int) -> dict | None:
        return self.systems.get(int(system_id))

    # --- Zona máster (heurística) ---
    def master_zone_id(self, system_id: int) -> Optional[int]:
        zones = self.zones_of_system(system_id)
        if not zones:
            return None
        system = self.get_system(system_id) or {}
        for key in ("master_zoneID", "masterZoneID", "masterzoneID"):
            try:
                master_id = int(system[key])
            except (KeyError, TypeError, ValueError):
                continue
            for zone in zones:
                try:
                    if int(zone.get("zoneID")) == master_id:
                        return master_id
                except (TypeError, ValueError):
                    continue
        for z in zones:
            for key in ("master", "is_master", "zone_master"):
                try:
                    if int(z.get(key, 0)) == 1:
                        return int(z.get("zoneID"))
                except Exception:
                    pass
            name = str(z.get("name") or "").lower()
            if "master" in name or "principal" in name:
                try:
                    return int(z.get("zoneID"))
                except Exception:
                    pass
        try:
            return min(int(z.get("zoneID")) for z in zones if "zoneID" in z)
        except Exception:
            return None

    # --- Seguir modo máster ---
    def is_follow_master_enabled(self, system_id: int) -> bool:
        return int(system_id) in self._follow_master_enabled

    def _schedule_follow_master(self, system_id: int) -> None:
        """Schedule at most one follow-master enforcement per system."""
        sid = int(system_id)
        current = self._follow_master_tasks.get(sid)
        if current is not None and not current.done():
            return
        task = self.hass.async_create_task(self._enforce_follow_master(sid))
        self._follow_master_tasks[sid] = task
        task.add_done_callback(
            lambda completed, system=sid: self._remove_follow_master_task(
                system,
                completed,
            )
        )

    def _remove_follow_master_task(
        self,
        system_id: int,
        task: asyncio.Task,
    ) -> None:
        if self._follow_master_tasks.get(system_id) is task:
            self._follow_master_tasks.pop(system_id, None)

    async def async_set_follow_master(self, system_id: int, enabled: bool) -> None:
        sid = int(system_id)
        if enabled:
            self._follow_master_enabled.add(sid)
            self._schedule_follow_master(sid)
        else:
            self._follow_master_enabled.discard(sid)

    async def _enforce_follow_master(self, system_id: int) -> None:
        sid = int(system_id)
        if sid not in self._follow_master_enabled:
            return
        mzid = self.master_zone_id(sid)
        if mzid is None:
            _LOGGER.debug("No master zone found for system %s; cannot enforce follow.", sid)
            return
        mz = self.get_zone(sid, mzid) or {}
        try:
            desired_on = int(mz.get("on", 0))
        except Exception:
            desired_on = 0
        desired_mode = None
        try:
            desired_mode = int(mz.get("mode"))
        except Exception:
            pass

        tasks = []
        for (s, zid), z in (self.data or {}).items():
            if s != sid:
                continue
            if zid == mzid:
                continue
            try:
                cur_on = int(z.get("on", 0))
            except Exception:
                cur_on = 0
            if cur_on != desired_on:
                tasks.append(
                    self.async_set_zone_params(
                        sid, zid, on=desired_on, request_refresh=False
                    )
                )
                continue
            if desired_on == 1 and desired_mode is not None:
                try:
                    cur_mode = int(z.get("mode"))
                    if cur_mode != desired_mode:
                        tasks.append(
                            self.async_set_zone_params(
                                sid, zid, mode=desired_mode, request_refresh=False
                            )
                        )
                except Exception:
                    pass

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
            self.hass.async_create_task(self.async_request_refresh())

    def _known_system_ids(self) -> list[int]:
        """System IDs conocidos a partir del último estado válido."""
        ids: set[int] = set()

        for (sid, _zid) in (self.data or {}).keys():
            try:
                ids.add(int(sid))
            except Exception:
                pass

        # The current HVAC poll has already populated self.systems before
        # IAQ polling runs, including during the coordinator's first refresh.
        for sid in (self.systems or {}).keys():
            try:
                ids.add(int(sid))
            except Exception:
                pass

        for (sid, _iid) in (self.iaqs or {}).keys():
            try:
                ids.add(int(sid))
            except Exception:
                pass

        for sid in (self.system_profiles or {}).keys():
            try:
                ids.add(int(sid))
            except Exception:
                pass

        if not ids:
            ids.add(1)

        return sorted(ids)

    # ---------------- fetchers ----------------

    async def _fetch_hvac_all(self) -> list[dict] | dict:
        """Realiza una única lectura broadcast igual que la biblioteca congelada."""
        payload = await self._post_json(
            "/hvac",
            {"systemID": 0, "zoneID": 0},
        )
        if isinstance(payload, (dict, list)) and self._extract_zone_list(payload):
            self.transport_hvac = "POST(0)"
            return payload

        self.transport_hvac = "EMPTY"
        return {"data": []}

    async def _fetch_hvac_zone(self, system_id: int, zone_id: int) -> dict | list:
        """Read back only the HVAC zone affected by the latest write."""
        request = build_zone_readback_payload(system_id, zone_id)
        payload = await self._post_json("/hvac", request)
        if isinstance(payload, (dict, list)) and self._extract_zone_list(payload):
            self.transport_hvac = f"POST({system_id}/{zone_id})"
            return payload

        self.transport_hvac = "EMPTY"
        return {"data": []}

    async def _fetch_hvac_system(self, sid: int) -> dict | None:
        try:
            payload = await self._get_json("/hvac", params={"systemid": sid})
            if isinstance(payload, dict):
                return payload
        except Exception:
            pass
        try:
            return await self._post_json("/hvac", {"systemID": sid})
        except Exception as e:
            _LOGGER.debug("HVAC system %s fetch failed: %s", sid, e)
            return None

    async def _fetch_iaq_all(self) -> list[dict] | None:
        """Read the IAQ sensor associated with each system using sensor ID zero."""
        combined: dict[tuple[int, int], dict] = {}
        successful_requests: list[str] = []
        if self._pending_hvac_commands:
            _LOGGER.debug("Deferring IAQ polling while an HVAC command is pending")
            return None
        self.iaq_request_diagnostics = {}

        for system_id in self._known_system_ids():
            if self._pending_hvac_commands:
                _LOGGER.debug("Deferring remaining IAQ requests while an HVAC command is pending")
                return None

            # The Local API resolves the IAQ sensor associated with this
            # specific system when iaqsensorID=0. Positive sensor IDs were
            # returning the same/global readings on this WebServer.
            sensor_ids = [0]

            for iaq_sensor_id in sensor_ids:
                request_data = {
                    "systemID": int(system_id),
                    "iaqsensorID": int(iaq_sensor_id),
                }
                try:
                    payload = await self._post_json(
                        "/iaq",
                        body=request_data,
                    )
                except Exception as err:
                    self.iaq_request_diagnostics[str(system_id)] = {
                        "request": request_data,
                        "error": type(err).__name__,
                    }
                    _LOGGER.debug(
                        "IAQ sensor %s/%s fetch failed: %s",
                        system_id,
                        iaq_sensor_id,
                        type(err).__name__,
                    )
                    continue

                # Keep the decoded WebServer payload before _extract_iaq_list()
                # normalizes field names or the coordinator associates records.
                self.iaq_request_diagnostics[str(system_id)] = {
                    "request": request_data,
                    "response": payload,
                }
                records = self._extract_iaq_list(payload)
                if not records:
                    continue

                successful_requests.append(f"{system_id}/{iaq_sensor_id}")
                for record in records:
                    item = dict(record)
                    item.setdefault("systemID", system_id)
                    item.setdefault("iaqsensorID", iaq_sensor_id)
                    try:
                        key = (int(item["systemID"]), int(item["iaqsensorID"]))
                    except (KeyError, TypeError, ValueError):
                        continue
                    combined[key] = item

        if combined:
            self.transport_iaq = f"POST({','.join(successful_requests)})"
            return list(combined.values())

        self.transport_iaq = "EMPTY"
        return []

    async def _fetch_webserver(self) -> dict | None:
        """Fetch webserver metadata, preferring the last successful method."""
        methods = ["GET", "POST"]
        if self.transport_webserver in methods:
            methods.remove(self.transport_webserver)
            methods.insert(0, self.transport_webserver)

        for method in methods:
            payload = (
                await self._get_json("/webserver")
                if method == "GET"
                else await self._post_json("/webserver", {})
            )
            if isinstance(payload, dict):
                self.transport_webserver = method
                return payload
        return None

    async def _ensure_integration_driver(self) -> None:
        if self._integration_checked or not self._register_integration_driver:
            return

        self._integration_checked = True

        try:
            info = await self._post_json("/integration", {})
        except Exception as err:
            _LOGGER.debug("Integration driver check failed: %s", err)
            return

        current = self._extract_driver(info)
        if current:
            self.driver = current

        if current and current.lower() not in ("integrator", INTEGRATION_DRIVER):
            _LOGGER.info("Leaving existing Airzone integration driver unchanged: %s", current)
            return

        if current and current.lower() == INTEGRATION_DRIVER:
            return

        try:
            result = await self._put_json("/integration", {"driver": INTEGRATION_DRIVER})
            updated = self._extract_driver(result)
            if updated:
                self.driver = updated
        except Exception as err:
            _LOGGER.debug("Integration driver registration failed: %s", err)

    # ---------------- update ----------------

    def _map_hvac_payload(self, hvac_payload: dict | list) -> dict[Tuple[int, int], dict]:
        """Normalize one HVAC response and refresh the cached system metadata."""
        extracted_zones = self._extract_zone_list(hvac_payload) or []
        mapped = self._map_zones(extracted_zones)
        if mapped:
            self._hvac_empty_reads = 0
        else:
            self._hvac_empty_reads += 1
            raise UpdateFailed(
                "HVAC update returned no valid zones "
                f"(transport={self.transport_hvac})"
            )

        extracted_systems = self._extract_system_list(hvac_payload)
        systems: dict[int, dict] = {
            int(item["systemID"]): item for item in extracted_systems if "systemID" in item
        }
        derived_systems = self._derive_systems_from_zones(extracted_zones)
        for sid, data in derived_systems.items():
            base = systems.setdefault(sid, {"systemID": sid})
            for key, value in data.items():
                base.setdefault(key, value)
        for sid in {sid for (sid, _zid) in mapped.keys()}:
            systems.setdefault(int(sid), {"systemID": int(sid)})
        self.systems = systems
        return mapped

    def _update_system_profiles(self, mapped: dict[Tuple[int, int], dict]) -> None:
        """Rebuild per-system profiles using the latest HVAC data and cached IAQ."""
        system_ids = sorted({sid for (sid, _z) in mapped.keys()})
        self.system_profiles = {}
        for sid in system_ids:
            prof = self._determine_system_profile(sid, mapped)
            prof["zone_count"] = len([1 for (s, _z) in mapped.keys() if s == sid])
            prof["iaq_count"] = len([1 for (s, _i) in self.iaqs.keys() if s == sid]) or (1 if sid in self.iaq_fallback else 0)
            self.system_profiles[sid] = prof

    def _build_airzone_data(self, mapped: dict[Tuple[int, int], dict]) -> AirzoneData:
        """Build the coordinator data object while preserving cached IAQ data."""
        return AirzoneData(
            mapped,
            (
                self.systems,
                self.webserver,
                self.iaqs,
                self.system_profiles,
                self.version,
                self.driver,
                self.transport_hvac,
                self.transport_iaq,
                self.transport_webserver,
                self.transport_scheme,
                self.iaq_update_success,
                self.webserver_update_success,
            ),
        )

    async def _async_update_data(self) -> dict[Tuple[int,int], dict]:
        """Run a refresh without publishing data overlapped by an HVAC command."""
        async with self._data_refresh_lock:
            if self._hvac_command_lock.locked() and self.data is not None:
                _LOGGER.debug(
                    "Deferring periodic refresh while an HVAC command is in progress"
                )
                return self.data

            command_generation = self._hvac_command_generation
            return await self._async_update_data_full(command_generation)

    async def async_refresh_hvac_only(
        self,
        expected_zone: tuple[int, int] | None = None,
        expected_values: dict[str, int | float | str] | None = None,
    ) -> None:
        """Confirm a write from a scoped zone read without replacing other zones."""
        if (expected_zone is None) != (expected_values is None):
            raise ValueError("expected_zone and expected_values must be provided together")

        self._pending_hvac_commands += 1
        try:
            async with self._data_refresh_lock:
                attempts = 8 if expected_zone is not None else 1
                mapped = None
                confirmed = False
                command_generation = self._hvac_command_generation

                for attempt in range(attempts):
                    try:
                        if expected_zone is None:
                            # Explicit unscoped refresh callers retain the full HVAC poll.
                            hvac_payload = await self._fetch_hvac_all()
                            mapped = self._map_hvac_payload(hvac_payload)
                            confirmed = True
                            break

                        hvac_payload = await self._fetch_hvac_zone(*expected_zone)
                        readback_zones = self._map_zones(
                            self._extract_zone_list(hvac_payload)
                        )
                        actual_zone = readback_zones.get(expected_zone)

                        if (
                            actual_zone is not None
                            and expected_values is not None
                            and hvac_readback_matches(actual_zone, expected_values)
                        ):
                            preserve_fields = (
                                ("setpoint",)
                                if expected_values.get("on") == 0
                                else (
                                    ()
                                    if "on" in expected_values
                                    else ("on",)
                                )
                            )
                            mapped = merge_hvac_zone_snapshot(
                                self.data,
                                actual_zone,
                                preserve_fields=preserve_fields,
                            )
                            confirmed = True
                            _LOGGER.debug(
                                "HVAC command generation %s confirmed zone %s after scoped readback attempt %s/%s",
                                command_generation,
                                expected_zone,
                                attempt + 1,
                                attempts,
                            )
                            break

                        actual_values = (
                            {
                                key: actual_zone.get(key)
                                for key in expected_values
                                if key in actual_zone
                            }
                            if actual_zone is not None and expected_values is not None
                            else None
                        )
                        _LOGGER.debug(
                            "HVAC command generation %s scoped readback attempt %s/%s for zone %s: expected=%s actual=%s",
                            command_generation,
                            attempt + 1,
                            attempts,
                            expected_zone,
                            expected_values,
                            actual_values,
                        )
                    except Exception as err:
                        if attempt == attempts - 1:
                            raise UpdateFailed(
                                f"HVAC post-write refresh error: {err}"
                            ) from err
                        _LOGGER.debug(
                            "HVAC post-write scoped readback attempt %s/%s failed: %s",
                            attempt + 1,
                            attempts,
                            type(err).__name__,
                        )

                    if attempt < attempts - 1:
                        await asyncio.sleep(0.5)

                if not confirmed or mapped is None:
                    raise HomeAssistantError(
                        "Airzone acknowledged the HVAC write, but the subsequent "
                        "one-zone HVAC readback did not confirm the requested state "
                        f"after {attempts} attempts"
                    )

                self._update_system_profiles(mapped)
                self.async_set_updated_data(self._build_airzone_data(mapped))
        finally:
            self._pending_hvac_commands = max(0, self._pending_hvac_commands - 1)

    async def _async_update_data_full(
        self, command_generation: int
    ) -> dict[Tuple[int,int], dict]:
        self._update_count += 1
        # 1) HVAC (todas las zonas)
        try:
            hvac_payload = await self._fetch_hvac_all()
        except Exception as e:
            raise UpdateFailed(f"HVAC fetch error: {e}") from e

        mapped = self._map_hvac_payload(hvac_payload)

        if not self.read_only:
            # 2) Webserver info (método exitoso recordado)
            if (
                self.webserver is None
                or self._update_count % self._metadata_refresh_every == 0
            ):
                try:
                    ws = await self._fetch_webserver()
                    if isinstance(ws, dict):
                        self.webserver = ws
                        self.webserver_update_success = True
                    elif self.webserver is not None:
                        self.webserver_update_success = False
                except Exception as e:
                    self.webserver_update_success = False
                    _LOGGER.debug("Webserver fetch error: %s", type(e).__name__)

            if not self.version:
                try:
                    version_payload = await self._post_json("/version", {})
                    detected_version = self._extract_version(version_payload)
                    if detected_version:
                        self.version = detected_version
                except Exception as e:
                    _LOGGER.debug("Version fetch error: %s", type(e).__name__)

            if not self.version and isinstance(self.webserver, dict):
                detected_version = self._extract_version(self.webserver)
                if detected_version:
                    self.version = detected_version

            await self._ensure_integration_driver()

        else:
            # Webserver metadata, version probing and driver registration remain
            # outside the read-only laboratory profile.
            self.webserver = None
            self.version = None
            self.iaq_fallback = {}
            self.webserver_update_success = False

        # 3) IAQ is independent from Webserver metadata and remains read-only.
        try:
            iaq_items = await self._fetch_iaq_all()
        except Exception as err:
            _LOGGER.debug("IAQ update failed: %s", type(err).__name__)
            iaq_items = []

        if iaq_items is not None:
            new_iaqs: dict[tuple[int, int], dict] = {}
            for item in iaq_items:
                try:
                    sid = int(item.get("systemID"))
                    iid = int(item.get("iaqsensorID"))
                    new_iaqs[(sid, iid)] = item
                except (TypeError, ValueError):
                    continue

            if new_iaqs:
                self.iaqs = new_iaqs
                self._iaq_empty_reads = 0
                self.iaq_update_success = True
            elif self.iaqs:
                self._iaq_empty_reads += 1
                if self.iaq_update_success:
                    _LOGGER.warning(
                        "IAQ update returned no data; IAQ entities will be unavailable"
                    )
                self.iaq_update_success = False
            else:
                self.iaqs = {}
                self.iaq_update_success = True

        # Do not publish a periodic snapshot if an HVAC command overlapped it.
        if self.data is not None and periodic_refresh_overlapped_command(
            command_generation,
            self._hvac_command_generation,
            self._hvac_command_lock.locked(),
        ):
            _LOGGER.debug(
                "Discarding periodic HVAC snapshot because a command overlapped the refresh"
            )
            return self.data

        # 4) Perfiles de sistema
        # While a zone is OFF, the Local API may report a stale/fallback
        # setpoint. Keep the last confirmed target until the zone is active again.
        mapped = preserve_off_zone_setpoints(self.data, mapped)
        self._update_system_profiles(mapped)

        # El perfil de laboratorio no ejecuta automatismos de escritura.

        return self._build_airzone_data(mapped)

    # ---------------- setters ----------------

    async def async_set_zone_params(
        self,
        system_id: int,
        zone_id: int,
        *,
        request_refresh: bool = True,
        **kwargs,
    ) -> dict | None:
        """Block all general climate changes in the laboratory profile."""
        raise HomeAssistantError(
            "Only one-zone setpoint changes are enabled in Airzone Control lab"
        )

    @serialize_hvac_command
    async def async_set_zone_temperature(
        self,
        system_id: int,
        zone_id: int,
        setpoint: float,
        *,
        request_refresh: bool = True,
    ) -> dict | list | None:
        """Write only the setpoint of one existing zone."""
        payload = build_zone_setpoint_payload(system_id, zone_id, setpoint)
        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_setpoint_response(result, system_id, zone_id)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err
        if request_refresh:
            await self.async_refresh_hvac_only(
                (system_id, zone_id), {"setpoint": float(setpoint)}
            )
        return result

    @serialize_hvac_command
    async def async_set_zone_power(
        self,
        system_id: int,
        zone_id: int,
        on: bool,
        *,
        request_refresh: bool = True,
    ) -> dict | list | None:
        """Write only the on/off state of one existing zone."""
        # Validate against the latest coordinator state, after the command
        # has acquired the serialization lock.
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError("The requested Airzone zone is not present in the last HVAC read")
        if on and power_control_hvac_mode_for_zone(zone) is None:
            raise HomeAssistantError(
                "Cannot safely enable the zone because its current mode is unknown"
            )

        payload = build_zone_power_payload(system_id, zone_id, on)
        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_power_response(result, system_id, zone_id, on)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err
        if request_refresh:
            expected_values: dict[str, int | float | str] = {"on": int(on)}
            if on and zone.get("setpoint") is not None:
                expected_values["setpoint"] = float(zone["setpoint"])
            await self.async_refresh_hvac_only(
                (system_id, zone_id), expected_values
            )
        return result

    @serialize_hvac_command
    async def async_set_zone_mode(
        self,
        system_id: int,
        zone_id: int,
        mode: int,
        *,
        request_refresh: bool = True,
    ) -> dict | list | None:
        """Change only the advertised operating mode of one zone and turn it on."""
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError("The requested Airzone zone is not present in the last HVAC read")
        allowed_codes = {
            code
            for hvac_mode, code in HVAC_TO_API_MODE.items()
            if hvac_mode in allowed_hvac_modes_for_zone(zone)
        }
        payload = validate_zone_mode_request(
            "PUT", "/hvac",
            {"systemID": system_id, "zoneID": zone_id, "on": 1, "mode": mode},
            allowed_codes,
        )
        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_mode_response(result, system_id, zone_id, mode)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err
        if request_refresh:
            expected_values: dict[str, int | float | str] = {
                "on": 1,
                "mode": mode,
            }
            try:
                zone_was_off = int(zone.get("on", 1)) == 0
            except (TypeError, ValueError):
                zone_was_off = False
            if zone_was_off and zone.get("setpoint") is not None:
                expected_values["setpoint"] = float(zone["setpoint"])
            await self.async_refresh_hvac_only(
                (system_id, zone_id), expected_values
            )
        return result

    @serialize_hvac_command
    async def async_set_zone_speed(
        self,
        system_id: int,
        zone_id: int,
        speed: int,
        *,
        request_refresh: bool = True,
    ) -> dict | list | None:
        """Change only an advertised fan speed for one zone."""
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError("The requested Airzone zone is not present in the last HVAC read")
        payload = validate_zone_speed_request(
            "PUT", "/hvac",
            {"systemID": system_id, "zoneID": zone_id, "on": 1, "speed": speed},
            allowed_zone_speeds(zone),
        )
        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_speed_response(result, system_id, zone_id, speed)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err
        if request_refresh:
            await self.async_refresh_hvac_only(
                (system_id, zone_id), {"on": 1, "speed": speed}
            )
        return result

    @serialize_hvac_command
    async def async_set_zone_stage(
        self,
        system_id: int,
        zone_id: int,
        *,
        stage_field: str,
        stage: int,
    ) -> dict | list | None:
        """Set one zone's heating/cooling stage and verify it through a fresh HVAC read.

        The PUT contains only systemID, zoneID and the stage field. A subsequent
        POST /hvac readback confirms the requested stage and unchanged zone power.
        """
        if stage_field not in ("heatstage", "coldstage"):
            raise HomeAssistantError("Only heatstage or coldstage may be changed")
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError("The requested Airzone zone is not present in the last HVAC read")
        try:
            current_on = int(zone.get("on"))
        except (TypeError, ValueError) as err:
            raise HomeAssistantError("The current zone power state is unavailable; stage was not sent") from err
        if current_on not in (0, 1):
            raise HomeAssistantError("The current zone power state is invalid; stage was not sent")

        payload = validate_zone_stage_request(
            "PUT",
            "/hvac",
            {"systemID": system_id, "zoneID": zone_id, stage_field: stage},
            stage_field,
            allowed_zone_stages(zone, stage_field),
        )
        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_stage_write_response(result)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err

        # Airzone documents a successful PUT as returning system parameters,
        # but the response shape does not guarantee a zone data[0] object.
        # Verify the actual applied value with the normal, read-only HVAC poll.
        try:
            await self.async_refresh_hvac_only(
                (system_id, zone_id),
                {"on": current_on, stage_field: stage},
            )
        except Exception as err:
            raise HomeAssistantError(
                "Airzone returned an acknowledgement for the stage write, but the subsequent one-zone HVAC readback failed"
            ) from err

        updated_zone = self.get_zone(system_id, zone_id)
        try:
            validate_zone_stage_response(
                updated_zone, system_id, zone_id, stage_field, stage, current_on
            )
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(
                f"Airzone accepted the stage request, but the subsequent HVAC readback did not confirm it: {err}"
            ) from err
        return result

    @serialize_hvac_command
    async def async_set_zone_eco_adapt(
        self,
        system_id: int,
        zone_id: int,
        eco_adapt: str,
    ) -> dict | list | None:
        """Change Eco-Adapt for one zone and verify it through a fresh HVAC read."""
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError(
                "The requested Airzone zone is not present in the last HVAC read"
            )
        if "eco_adapt" not in zone:
            raise HomeAssistantError(
                "This zone does not expose Eco-Adapt; no write was sent"
            )
        try:
            current_on = int(zone.get("on"))
        except (TypeError, ValueError) as err:
            raise HomeAssistantError(
                "The current zone power state is unavailable; Eco-Adapt was not sent"
            ) from err
        if current_on not in (0, 1):
            raise HomeAssistantError(
                "The current zone power state is invalid; Eco-Adapt was not sent"
            )

        try:
            payload = validate_zone_eco_adapt_request(
                "PUT",
                "/hvac",
                {
                    "systemID": system_id,
                    "zoneID": zone_id,
                    "eco_adapt": eco_adapt,
                },
            )
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err

        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_eco_adapt_write_response(result)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err

        try:
            await self.async_refresh_hvac_only(
                (system_id, zone_id),
                {"on": current_on, "eco_adapt": payload["eco_adapt"]},
            )
        except Exception as err:
            raise HomeAssistantError(
                "Airzone acknowledged the Eco-Adapt write, but the subsequent one-zone HVAC readback failed"
            ) from err

        updated_zone = self.get_zone(system_id, zone_id)
        try:
            validate_zone_eco_adapt_response(
                updated_zone,
                system_id,
                zone_id,
                payload["eco_adapt"],
                current_on,
            )
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(
                f"Airzone acknowledged Eco-Adapt, but the subsequent HVAC readback did not confirm it: {err}"
            ) from err
        return result

    @serialize_hvac_command
    async def async_set_zone_ionization_mode(
        self,
        system_id: int,
        zone_id: int,
        aq_mode: int,
    ) -> dict | list | None:
        """Set one zone's ionization mode and verify it through a fresh HVAC read."""
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError(
                "The requested Airzone zone is not present in the last HVAC read"
            )
        if "aq_mode" not in zone:
            raise HomeAssistantError(
                "This zone does not expose an ionization mode; no write was sent"
            )
        try:
            current_on = int(zone.get("on"))
            current_mode = int(zone.get("aq_mode"))
        except (TypeError, ValueError) as err:
            raise HomeAssistantError(
                "The current zone power or ionization mode is unavailable; no write was sent"
            ) from err
        if current_on not in (0, 1):
            raise HomeAssistantError(
                "The current zone power state is invalid; ionization mode was not sent"
            )
        if current_mode not in (0, 1, 2):
            raise HomeAssistantError(
                "The current ionization mode is unsupported; no write was sent"
            )

        try:
            payload = validate_zone_ionization_request(
                "PUT",
                "/hvac",
                {
                    "systemID": system_id,
                    "zoneID": zone_id,
                    "aq_mode": aq_mode,
                },
            )
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err

        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_ionization_write_response(result)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err

        try:
            await self.async_refresh_hvac_only(
                (system_id, zone_id),
                {"on": current_on, "aq_mode": payload["aq_mode"]},
            )
        except Exception as err:
            raise HomeAssistantError(
                "Airzone acknowledged the ionization mode write, but the subsequent one-zone HVAC readback failed"
            ) from err

        updated_zone = self.get_zone(system_id, zone_id)
        try:
            validate_zone_ionization_response(
                updated_zone,
                system_id,
                zone_id,
                payload["aq_mode"],
                current_on,
            )
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(
                f"Airzone acknowledged ionization mode, but the subsequent HVAC readback did not confirm it: {err}"
            ) from err
        return result

    @serialize_hvac_command
    async def async_set_zone_sleep(
        self,
        system_id: int,
        zone_id: int,
        sleep: int,
        *,
        request_refresh: bool = True,
    ) -> dict | list | None:
        """Set a zone Sleep timeout without changing its current on/off state."""
        zone = self.get_zone(system_id, zone_id)
        if zone is None:
            raise HomeAssistantError("The requested Airzone zone is not present in the last HVAC read")
        try:
            current_on = int(zone.get("on"))
        except (TypeError, ValueError) as err:
            raise HomeAssistantError("The current zone on state is unavailable; Sleep was not sent") from err
        if current_on not in (0, 1):
            raise HomeAssistantError("The current zone on state is invalid; Sleep was not sent")

        payload = validate_zone_sleep_request(
            "PUT", "/hvac",
            {"systemID": system_id, "zoneID": zone_id, "on": current_on, "sleep": sleep},
        )
        result = await self._put_json("/hvac", payload)
        try:
            validate_zone_sleep_response(result, system_id, zone_id, current_on, sleep)
        except AirzoneWritePolicyError as err:
            raise HomeAssistantError(str(err)) from err
        if request_refresh:
            await self.async_refresh_hvac_only(
                (system_id, zone_id),
                {"on": current_on, "sleep": sleep},
            )
        return result

    async def async_set_iaq_params(
        self,
        system_id: int,
        iaq_id: int,
        **kwargs,
    ) -> dict | None:
        """Bloquea cualquier cambio IAQ en el perfil experimental."""
        raise HomeAssistantError(
            "Airzone Control lab está en modo de solo lectura; no se envió ninguna orden"
        )

    async def async_close(self) -> None:
        """No persistent HTTP session is held by the lab transport."""
