from __future__ import annotations

import logging
from typing import Dict, List, Optional

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN
from .coordinator import AirzoneCoordinator
from .write_policy import allowed_zone_speeds, allowed_zone_stages

_LOGGER = logging.getLogger(__name__)

MODE_OPTIONS: dict[int, str] = {
    2: "cool",
    3: "heat",
    4: "fan_only",
    5: "dry",
    7: "auto",
}
VENT_OPTIONS: dict[int, str] = {
    0: "off",
    1: "manual",
    2: "auto",
}
ECO_ADAPT_OPTIONS = ("off", "manual", "a", "a_p", "a_pp")
IONIZATION_MODE_OPTIONS = {0: "off", 1: "on", 2: "auto"}


def _migrate_sleep_entity_ids(hass: HomeAssistant, coord: AirzoneCoordinator) -> None:
    """Rename only untouched legacy Sleep entity IDs to include their function."""
    registry = er.async_get(hass)

    for (system_id, zone_id), zone in (coord.data or {}).items():
        if "sleep" not in zone:
            continue

        unique_id = coord.scoped_unique_id(
            f"{DOMAIN}_zone_{system_id}_{zone_id}_sleep"
        )
        old_entity_id = registry.async_get_entity_id("select", DOMAIN, unique_id)
        if old_entity_id is None:
            continue

        registry_entry = registry.async_get(old_entity_id)
        if registry_entry is None or registry_entry.name is not None:
            # Preserve IDs that the user has already renamed in the UI.
            continue

        zone_name = zone.get("name") or f"Zona {system_id}/{zone_id}"
        legacy_entity_id = f"select.{slugify(zone_name)}"
        if old_entity_id != legacy_entity_id:
            # Do not alter IDs that have already been customized.
            continue

        new_object_id = slugify(f"{zone_name} sleep_mode")
        new_entity_id = f"select.{new_object_id}"
        if new_entity_id == old_entity_id or registry.async_get(new_entity_id):
            continue

        try:
            registry.async_update_entity(
                old_entity_id,
                new_entity_id=new_entity_id,
            )
            _LOGGER.debug(
                "Renamed Sleep entity for zone %s/%s: %s -> %s",
                system_id,
                zone_id,
                old_entity_id,
                new_entity_id,
            )
        except ValueError:
            _LOGGER.warning(
                "Could not rename Sleep entity %s to %s",
                old_entity_id,
                new_entity_id,
            )


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities
) -> None:
    data = hass.data.get(DOMAIN, {})
    coord: AirzoneCoordinator | None = None
    if isinstance(data, dict):
        bundle = data.get(entry.entry_id)
        if isinstance(bundle, dict):
            coord = bundle.get("coordinator")
    if not isinstance(coord, AirzoneCoordinator):
        # compat legacy
        if isinstance(data, AirzoneCoordinator):
            coord = data
    if not isinstance(coord, AirzoneCoordinator):
        _LOGGER.warning("AirzoneCoordinator not found; aborting select setup.")
        return

    # The local lab coordinator keeps the generic read_only flag enabled.
    # Its dedicated speed and Sleep writers are individually allow-listed.
    _migrate_sleep_entity_ids(hass, coord)
    read_only = bool(getattr(coord, "read_only", False))
    entities: List[SelectEntity] = []

    if not read_only:
        # MODO GLOBAL por SISTEMA
        system_ids = sorted({sid for (sid, _zid) in (coord.data or {}).keys()})
        for sid in system_ids:
            entities.append(GlobalModeSelect(coord, sid))

    # VELOCIDAD y SLEEP por ZONA
    for (sid, zid), z in (coord.data or {}).items():
        if not read_only and ("mode" in z or isinstance(z.get("modes"), list)):
            entities.append(ZoneModeSelect(coord, sid, zid))
        try:
            has_speed_values = isinstance(z.get("speed_values"), list) and len(z.get("speed_values")) > 0
            has_speeds = int(z.get("speeds", 0) or 0) > 0
            has_speed_field = "speed" in z
            if has_speed_values or has_speeds or has_speed_field:
                entities.append(ZoneFanSpeedSelect(coord, sid, zid))
        except Exception:
            pass

        if "sleep" in z:
            entities.append(
                ZoneFieldSelect(
                    coord, sid, zid,
                    name="Sleep",
                    unique_suffix="sleep",
                    field="sleep",
                    default_values=[0, 30, 60, 90],
                    labels={0: "off", 30: "30_min", 60: "60_min", 90: "90_min"},
                )
            )

        # Eco-Adapt is readable per zone and has a dedicated experimental writer.
        if (
            isinstance(z.get("eco_adapt"), str)
            and z.get("eco_adapt", "").strip().lower() in ECO_ADAPT_OPTIONS
        ):
            entities.append(ZoneEcoAdaptSelect(coord, sid, zid))

        # Ionization mode is exposed only when the HVAC payload reports a supported value.
        try:
            ionization_mode = int(z.get("aq_mode"))
        except (TypeError, ValueError):
            ionization_mode = -1
        if ionization_mode in IONIZATION_MODE_OPTIONS:
            entities.append(ZoneIonizationModeSelect(coord, sid, zid))

        # Heating/cooling stages are independent of the HVAC operating mode.
        # Expose each selector only when the zone reports its active stage and
        # advertises more than one available stage.
        heat_stage_values = sorted(allowed_zone_stages(z, "heatstage"))
        if "heatStage" in z and len(heat_stage_values) > 1:
            entities.append(
                ZoneFieldSelect(
                    coord, sid, zid,
                    name="Etapa de calor",
                    unique_suffix="heat_stage",
                    field="heatStage",
                    default_values=heat_stage_values,
                    labels={1: "air", 2: "radiant", 3: "combined"},
                    write_field="heatstage",
                    include_current=False,
                )
            )

        cold_stage_values = sorted(allowed_zone_stages(z, "coldstage"))
        if "coldStage" in z and len(cold_stage_values) > 1:
            entities.append(
                ZoneFieldSelect(
                    coord, sid, zid,
                    name="Etapa de frío",
                    unique_suffix="cold_stage",
                    field="coldStage",
                    default_values=cold_stage_values,
                    labels={1: "air", 2: "radiant", 3: "combined"},
                    write_field="coldstage",
                    include_current=False,
                )
            )

        if not read_only:
            if isinstance(z.get("slats_v_values"), list) and z.get("slats_v_values"):
                entities.append(ZoneFieldSelect(coord, sid, zid, name="Vertical slats", unique_suffix="slats_vertical", field="slats_vertical", values_key="slats_v_values"))
            if isinstance(z.get("slats_h_values"), list) and z.get("slats_h_values"):
                entities.append(ZoneFieldSelect(coord, sid, zid, name="Horizontal slats", unique_suffix="slats_horizontal", field="slats_horizontal", values_key="slats_h_values"))
            if isinstance(z.get("slats_vswing_values"), list) and z.get("slats_vswing_values"):
                entities.append(ZoneFieldSelect(coord, sid, zid, name="Vertical swing", unique_suffix="slats_vswing", field="slats_vswing", values_key="slats_vswing_values"))
            if isinstance(z.get("slats_hswing_values"), list) and z.get("slats_hswing_values"):
                entities.append(ZoneFieldSelect(coord, sid, zid, name="Horizontal swing", unique_suffix="slats_hswing", field="slats_hswing", values_key="slats_hswing_values"))
            if isinstance(z.get("erv_mode_values"), list) and z.get("erv_mode_values"):
                entities.append(ZoneFieldSelect(coord, sid, zid, name="ERV mode", unique_suffix="erv_mode", field="erv_mode", values_key="erv_mode_values"))

    # IAQ: se mantiene oculto en el perfil local de laboratorio.
    if not read_only and isinstance(getattr(coord, "iaqs", None), dict):
        for (sid, iid), iaq in coord.iaqs.items():
            if "iaq_mode_vent" in iaq:
                entities.append(IAQVentModeSelect(coord, sid, iid))

    async_add_entities(entities)


# ======================= SELECT: ZONA (MODO) ========================

class ZoneModeSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    """Selector 'Modo' por zona (aplica solo a esa zona)."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "mode"

    def __init__(self, coordinator: AirzoneCoordinator, system_id: int, zone_id: int) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._zid = int(zone_id)
        self._attr_unique_id = coordinator.scoped_unique_id(f"{DOMAIN}_zone_{self._sid}_{self._zid}_mode")
        z = coordinator.get_zone(system_id, zone_id) or {}
        self._device_name = z.get("name") or f"Zona {self._sid}/{self._zid}"

    # ---- helpers ----
    def _zone(self) -> dict:
        return self.coordinator.get_zone(self._sid, self._zid) or {}

    def _zone_modes_codes(self) -> List[int]:
        """Modos enumerados para esta zona."""
        z = self._zone()
        zm = z.get("modes")
        codes: List[int] = []
        if isinstance(zm, list) and zm:
            try:
                codes = [int(x) for x in zm]
            except Exception:
                codes = []
        if not codes:
            try:
                cur = int(z.get("mode"))
                if cur:
                    codes = [cur]
            except Exception:
                pass
        known = [c for c in [2, 3, 4, 5, 7] if c in codes]
        return known

    # -------- SelectEntity --------
    @property
    def available(self) -> bool:
        return super().available and bool(self._zone())

    @property
    def device_info(self) -> DeviceInfo:
        z = self._zone()
        name = z.get("name") or f"Zona {self._sid}/{self._zid}"
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.scoped_device_identifier(f"{self._sid}-{self._zid}"))},
            name=name,
            manufacturer="Airzone",
            model="Local API zone",
        )

    @property
    def options(self) -> List[str]:
        return ["off", *(MODE_OPTIONS[code] for code in self._zone_modes_codes())]

    @property
    def current_option(self) -> Optional[str]:
        z = self._zone()
        try:
            if int(z.get("on", 0)) == 0:
                return "off"
        except Exception:
            pass
        try:
            return MODE_OPTIONS.get(int(z.get("mode")))
        except Exception:
            return None

    async def async_select_option(self, option: str) -> None:
        option = str(option or "").strip()
        if option not in self.options:
            _LOGGER.debug(
                "Opción '%s' no válida para zona %s/%s; opciones: %s",
                option, self._sid, self._zid, self.options
            )
            return
        if option == "off":
            await self.coordinator.async_set_zone_params(self._sid, self._zid, on=0)
            return

        # buscar código del nombre
        for code, mode_option in MODE_OPTIONS.items():
            if mode_option == option:
                await self.coordinator.async_set_zone_params(self._sid, self._zid, on=1, mode=int(code))
                return

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()


# ======================= SELECT: SISTEMA (MODO GLOBAL) ========================

class GlobalModeSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    """Selector 'Modo' global por sistema (aplica a todas las zonas).

    Debe imitar el comportamiento de la app de Airzone:
      - El modo global se refleja en el campo `mode` (aunque todas las zonas estén apagadas).
      - Al poner 'Apagado/Stop' se aplica en broadcast y apaga todas las zonas (on=0).
      - Al elegir un modo (calor/frío/ventilación/...) SOLO se cambia el `mode` en broadcast,
        sin encender zonas automáticamente.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "mode_global"

    def __init__(self, coordinator: AirzoneCoordinator, system_id: int) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._attr_unique_id = coordinator.scoped_unique_id(f"{DOMAIN}_system_{self._sid}_mode_global")

    # --- helpers ---
    def _zones(self) -> List[dict]:
        return self.coordinator.zones_of_system(self._sid)

    def _rep_zone(self) -> Optional[dict]:
        """Devuelve una zona representativa para leer el modo global.

        Si existe master_zoneID y coincide con zoneID, se prioriza esa zona.
        """
        zones = self._zones()
        if not zones:
            return None
        for z in zones:
            try:
                zid = int(z.get("zoneID"))
                mid = int(z.get("master_zoneID", zid))
                if zid == mid:
                    return z
            except Exception:
                continue
        return zones[0]

    def _detect_stop_code(self) -> int:
        """Detecta el código STOP/OFF soportado por el sistema (normalmente 1; a veces 0)."""
        codes: set[int] = set()
        for z in self._zones():
            zm = z.get("modes")
            if isinstance(zm, list):
                for x in zm:
                    try:
                        codes.add(int(x))
                    except Exception:
                        continue
        if 1 in codes:
            return 1
        if 0 in codes:
            return 0
        rz = self._rep_zone()
        if rz:
            try:
                cm = int(rz.get("mode"))
                if cm in (0, 1):
                    return cm
            except Exception:
                pass
        return 1

    def _sys_modes_codes(self) -> List[int]:
        """Códigos de modo disponibles (dinámico), sin incluir OFF/STOP."""
        zones = self._zones()
        codes: set[int] = set()
        for z in zones:
            zm = z.get("modes")
            if isinstance(zm, list) and zm:
                for x in zm:
                    try:
                        codes.add(int(x))
                    except Exception:
                        continue
            else:
                try:
                    codes.add(int(z.get("mode")))
                except Exception:
                    continue

        # OFF/STOP se representa como opción 'Apagado' (label)
        codes.discard(0)
        codes.discard(1)

        if not codes:
            return []

        canonical = [2, 3, 4, 5, 7]
        out: List[int] = [c for c in canonical if c in codes]
        extra = sorted([c for c in codes if c not in out])
        out.extend(extra)
        return out

    # -------- SelectEntity --------
    @property
    def available(self) -> bool:
        return super().available and bool(self._zones())

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.scoped_device_identifier(f"system-{self._sid}"))},
            name=f"System {self._sid}",
        )

    @property
    def options(self) -> List[str]:
        out: List[str] = ["off"]

        for c in self._sys_modes_codes():
            name = MODE_OPTIONS.get(c, f"mode_{c}")
            if name not in out:
                out.append(name)

        return out

    @property
    def current_option(self) -> Optional[str]:
        z = self._rep_zone()
        if not z:
            return None

        try:
            code = int(z.get("mode"))
        except Exception:
            return None

        if code in (0, 1):
            return "off"

        return MODE_OPTIONS.get(code, f"mode_{code}")

    async def async_select_option(self, option: str) -> None:
        option = str(option or "").strip()
        if option not in self.options:
            return

        # STOP/OFF global: mode=STOP + on=0 en broadcast
        if option == "off":
            stop_code = self._detect_stop_code()
            await self.coordinator.async_set_zone_params(self._sid, 0, mode=int(stop_code), on=0)
            return

        # Otros modos: solo cambia el `mode` en broadcast
        code: Optional[int] = None
        for c in self._sys_modes_codes():
            name = MODE_OPTIONS.get(c, f"mode_{c}")
            if name == option:
                code = int(c)
                break

        if code is None:
            try:
                import re as _re
                m = _re.match(r"^mode_(\d+)$", option)
                if m:
                    code = int(m.group(1))
            except Exception:
                code = None

        if code is None:
            return

        await self.coordinator.async_set_zone_params(self._sid, 0, mode=int(code))

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()


# ======================= SELECT: ZONA (VELOCIDAD) ========================

class ZoneFanSpeedSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    """Selector de **velocidad** del ventilador por zona."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "speed"

    def __init__(self, coordinator: AirzoneCoordinator, system_id: int, zone_id: int) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._zid = int(zone_id)
        self._attr_unique_id = coordinator.scoped_unique_id(f"{DOMAIN}_zone_{self._sid}_{self._zid}_speed")
        z = coordinator.get_zone(system_id, zone_id) or {}
        self._device_name = z.get("name") or f"Zona {self._sid}/{self._zid}"

    # ---- helpers ----
    def _zone(self) -> dict:
        return self.coordinator.get_zone(self._sid, self._zid) or {}

    def _speed_values(self) -> List[int]:
        return sorted(allowed_zone_speeds(self._zone()))

    def _label_for(self, value: int) -> str:
        return "auto" if value == 0 else f"speed_{value}"

    def _rev_map(self) -> Dict[str, int]:
        return {self._label_for(v): v for v in self._speed_values()}

    # -------- SelectEntity --------
    @property
    def available(self) -> bool:
        try:
            return super().available and bool(self._speed_values())
        except Exception:
            return False

    @property
    def device_info(self) -> DeviceInfo:
        z = self._zone()
        name = z.get("name") or f"Zona {self._sid}/{self._zid}"
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.scoped_device_identifier(f"{self._sid}-{self._zid}"))},
            name=name,
            manufacturer="Airzone",
            model="Local API zone",
        )

    @property
    def options(self) -> List[str]:
        return [self._label_for(v) for v in self._speed_values()]

    @property
    def current_option(self) -> Optional[str]:
        z = self._zone()
        try:
            cur = int(z.get("speed"))
            return self._label_for(cur)
        except Exception:
            return None

    async def async_select_option(self, option: str) -> None:
        option = str(option or "").strip()
        rev = self._rev_map()
        if option not in rev:
            _LOGGER.debug(
                "Opción de velocidad no válida zona %s/%s: %s (opciones: %s)",
                self._sid, self._zid, option, list(rev)
            )
            return
        value = int(rev[option])
        await self.coordinator.async_set_zone_speed(self._sid, self._zid, speed=value)

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()


# ======================= SELECT: IAQ (MODO VENTILACIÓN) ========================

class IAQVentModeSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    """Selector del 'modo de ventilación' de la sonda IAQ (iaq_mode_vent)."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "ventilation"

    _VENT_CODES = [0, 1, 2]  # 0=Off, 1=Manual, 2=Auto

    def __init__(self, coordinator: AirzoneCoordinator, system_id: int, iaq_id: int) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._iid = int(iaq_id)
        self._attr_unique_id = coordinator.scoped_unique_id(f"{DOMAIN}_iaq_{self._sid}_{self._iid}_ventilation")
        iaq = coordinator.get_iaq(system_id, iaq_id) or {}
        self._device_name = iaq.get("name") or f"IAQ {self._sid}/{self._iid}"

    # Helpers
    def _iaq(self) -> dict:
        return self.coordinator.get_iaq(self._sid, self._iid) or {}

    # SelectEntity
    @property
    def available(self) -> bool:
        d = self._iaq()
        key = (self._sid, self._iid)
        return (
            super().available
            and "iaq_mode_vent" in d
            and getattr(self.coordinator, "iaq_update_success", True)
            and key not in getattr(self.coordinator, "cloud_stale_iaqs", set())
        )

    @property
    def device_info(self) -> DeviceInfo:
        iaq = self._iaq()
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.scoped_device_identifier(f"iaq-{self._sid}-{self._iid}"))},
            name=iaq.get("name") or f"IAQ {self._sid}/{self._iid}",
            manufacturer="Airzone",
            model="IAQ Sensor",
        )

    @property
    def options(self) -> List[str]:
        return [VENT_OPTIONS[code] for code in self._VENT_CODES]

    @property
    def current_option(self) -> Optional[str]:
        iaq = self._iaq()
        try:
            code = int(iaq.get("iaq_mode_vent"))
            return VENT_OPTIONS.get(code)
        except Exception:
            return None

    async def async_select_option(self, option: str) -> None:
        option = str(option or "").strip()
        code = None
        for cand in self._VENT_CODES:
            if VENT_OPTIONS[cand] == option:
                code = cand
                break
        if code is None:
            _LOGGER.debug("Opción de ventilación IAQ no válida: %s", option)
            return
        await self.coordinator.async_set_iaq_params(self._sid, self._iid, iaq_mode_vent=int(code))

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()



class ZoneEcoAdaptSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    """Select the Eco-Adapt level for one zone."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "eco_adapt"

    def __init__(
        self,
        coordinator: AirzoneCoordinator,
        system_id: int,
        zone_id: int,
    ) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._zid = int(zone_id)
        self._attr_unique_id = coordinator.scoped_unique_id(
            f"{DOMAIN}_zone_{self._sid}_{self._zid}_eco_adapt"
        )

    def _zone(self) -> dict:
        return self.coordinator.get_zone(self._sid, self._zid) or {}

    @property
    def available(self) -> bool:
        zone = self._zone()
        return (
            super().available
            and bool(zone)
            and isinstance(zone.get("eco_adapt"), str)
            and zone.get("eco_adapt", "").strip().lower() in ECO_ADAPT_OPTIONS
        )

    @property
    def device_info(self) -> DeviceInfo:
        zone = self._zone()
        return DeviceInfo(
            identifiers={
                (
                    DOMAIN,
                    self.coordinator.scoped_device_identifier(
                        f"{self._sid}-{self._zid}"
                    ),
                )
            },
            name=zone.get("name") or f"Zona {self._sid}/{self._zid}",
            manufacturer="Airzone",
            model="Local API zone",
        )

    @property
    def options(self) -> List[str]:
        return list(ECO_ADAPT_OPTIONS)

    @property
    def current_option(self) -> Optional[str]:
        value = self._zone().get("eco_adapt")
        if not isinstance(value, str):
            return None
        normalized = value.strip().lower()
        return normalized if normalized in ECO_ADAPT_OPTIONS else None

    async def async_select_option(self, option: str) -> None:
        value = str(option or "").strip().lower()
        if value not in ECO_ADAPT_OPTIONS:
            return
        await self.coordinator.async_set_zone_eco_adapt(
            self._sid, self._zid, value
        )

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()


class ZoneIonizationModeSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    """Select the ionization mode for one zone."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "ionization_mode"

    def __init__(
        self,
        coordinator: AirzoneCoordinator,
        system_id: int,
        zone_id: int,
    ) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._zid = int(zone_id)
        self._attr_unique_id = coordinator.scoped_unique_id(
            f"{DOMAIN}_zone_{self._sid}_{self._zid}_ionization_mode"
        )

    def _zone(self) -> dict:
        return self.coordinator.get_zone(self._sid, self._zid) or {}

    @property
    def available(self) -> bool:
        zone = self._zone()
        try:
            mode = int(zone.get("aq_mode"))
        except (TypeError, ValueError):
            return False
        return super().available and bool(zone) and mode in IONIZATION_MODE_OPTIONS

    @property
    def device_info(self) -> DeviceInfo:
        zone = self._zone()
        return DeviceInfo(
            identifiers={
                (
                    DOMAIN,
                    self.coordinator.scoped_device_identifier(
                        f"{self._sid}-{self._zid}"
                    ),
                )
            },
            name=zone.get("name") or f"Zona {self._sid}/{self._zid}",
            manufacturer="Airzone",
            model="Local API zone",
        )

    @property
    def options(self) -> List[str]:
        return list(IONIZATION_MODE_OPTIONS.values())

    @property
    def current_option(self) -> Optional[str]:
        try:
            return IONIZATION_MODE_OPTIONS.get(int(self._zone().get("aq_mode")))
        except (TypeError, ValueError):
            return None

    async def async_select_option(self, option: str) -> None:
        value = str(option or "").strip().lower()
        reverse = {label: code for code, label in IONIZATION_MODE_OPTIONS.items()}
        if value not in reverse:
            return
        await self.coordinator.async_set_zone_ionization_mode(
            self._sid, self._zid, reverse[value]
        )

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()


class ZoneFieldSelect(CoordinatorEntity[AirzoneCoordinator], SelectEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: AirzoneCoordinator,
        system_id: int,
        zone_id: int,
        *,
        name: str,
        unique_suffix: str,
        field: str,
        values_key: str | None = None,
        default_values: list[int] | None = None,
        labels: dict[int, str] | None = None,
        write_field: str | None = None,
        include_current: bool = True,
    ) -> None:
        super().__init__(coordinator)
        self._sid = int(system_id)
        self._zid = int(zone_id)
        self._field = field
        self._write_field = write_field or field
        self._include_current = include_current
        self._values_key = values_key
        self._default_values = list(default_values or [])
        self._labels = dict(labels or {})
        if field == "sleep":
            # Use a translated function name, combined with the zone name.
            self._attr_has_entity_name = True
            self._attr_translation_key = "sleep_mode"
        elif field in ("heatStage", "coldStage"):
            # Keep the stage's translated function name instead of falling
            # back to the device name alone (e.g. "Comedor").
            self._attr_has_entity_name = True
            self._attr_translation_key = unique_suffix
        else:
            self._attr_translation_key = unique_suffix
            self._attr_name = None
        self._fallback_name = name
        self._attr_unique_id = coordinator.scoped_unique_id(f"{DOMAIN}_zone_{self._sid}_{self._zid}_{unique_suffix}")

    def _zone(self) -> dict:
        return self.coordinator.get_zone(self._sid, self._zid) or {}

    def _values(self) -> List[int]:
        zone = self._zone()
        values: List[int] = []

        if self._values_key:
            raw = zone.get(self._values_key)
            if isinstance(raw, list):
                for item in raw:
                    try:
                        value = int(item)
                    except Exception:
                        continue
                    if value not in values:
                        values.append(value)

        if not values:
            values = list(self._default_values)

        current = zone.get(self._field)
        try:
            current_value = int(current)
        except Exception:
            current_value = None
        if (
            current_value is not None
            and current_value not in values
            and self._field != "sleep"
            and self._include_current
        ):
            values.append(current_value)

        return values

    def _label_for(self, value: int) -> str:
        return self._labels.get(value, str(value))

    def _value_for_option(self, option: str) -> Optional[int]:
        for value in self._values():
            if self._label_for(value) == option:
                return value
        return None

    @property
    def available(self) -> bool:
        return super().available and bool(self._zone()) and bool(self._values())

    @property
    def device_info(self) -> DeviceInfo:
        z = self._zone()
        name = z.get("name") or f"Zona {self._sid}/{self._zid}"
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.scoped_device_identifier(f"{self._sid}-{self._zid}"))},
            name=name,
            manufacturer="Airzone",
            model="Local API zone",
        )

    @property
    def options(self) -> List[str]:
        return [self._label_for(value) for value in self._values()]

    @property
    def current_option(self) -> Optional[str]:
        try:
            return self._label_for(int(self._zone().get(self._field)))
        except Exception:
            return None

    async def async_select_option(self, option: str) -> None:
        value = self._value_for_option(str(option or "").strip())
        if value is None:
            return
        if self._field == "sleep":
            await self.coordinator.async_set_zone_sleep(self._sid, self._zid, sleep=int(value))
            return
        if self._write_field in ("heatstage", "coldstage"):
            await self.coordinator.async_set_zone_stage(
                self._sid,
                self._zid,
                stage_field=self._write_field,
                stage=int(value),
            )
            return
        await self.coordinator.async_set_zone_params(
            self._sid, self._zid, **{self._write_field: int(value)}
        )

    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()
