[Leer en español](CHANGELOG.es.md)

# Changelog

## 1.10.1 - Preserve the target setpoint while a zone is OFF

This stable release includes the target-setpoint preservation fix validated on the physical installation.

### Fixed

- A power-off readback no longer replaces the last confirmed target setpoint with the fallback value returned by the Local API.
- Periodic full HVAC snapshots retain that target while the zone remains OFF, so a later poll cannot roll Home Assistant back to the fallback value.
- Turning a zone on validates both the power state and the retained setpoint when one is available. Switching from OFF to an operating mode performs the same setpoint check.
- An explicit setpoint write while OFF remains authoritative after its own readback confirms the requested value.
- The API continues to supply the other zone fields, including the separate heating and cooling setpoints.

### Validation

- GitHub Actions completed successfully: Python compilation, unit tests and JSON manifest validation.
- Verified on the physical installation: setpoint change from 17 to 19 °C, power off, periodic refresh for more than 70 seconds, setpoint change while OFF (19 to 18 °C), a second periodic refresh for more than 70 seconds, and subsequent power on. Home Assistant retained OFF and the expected setpoint; after power-on, Home Assistant and the Blueface controller both showed ON and 18 °C.

## 1.10.0 - Stable release

Airzone Control (JoC4S) `1.10.0` promotes the tested development line to a stable release.

### Highlights

- Uses the distinct display name **Airzone Control (JoC4S)** in the integration manifest and HACS metadata to distinguish this maintained variant from the upstream integration. The technical domain `airzone_control` remains unchanged.
- Improves Local API HVAC command responsiveness. Pending HVAC writes take priority over remaining IAQ reads; any IAQ request already in progress is allowed to finish.
- After a successful HVAC write, the immediate confirmation refresh reads HVAC only instead of waiting for the per-system IAQ requests.
- Keeps periodic IAQ polling enabled and retains the most recent valid IAQ values when a polling cycle is deferred for an HVAC command.
- Adds a Local API polling slider from 5 to 60 seconds in 1-second steps. The default remains 60 seconds; Cloud API keeps a 15-second minimum and 30-second default.
- Retains the validated per-zone HVAC controls, dynamic sensors, select entities and the read-only Cloud API profiles.
- Preserves existing entity IDs and unique IDs.

### Known limitations

- Cloud API remains read-only.
- Airzone AIR sensors are not exposed by the Local API profile and are not controlled by this release. Cloud API support is deferred until the relevant endpoints and supported operations can be verified.
- On the tested Local API WebServer (`1.80`, firmware `4.21`), requests for different system IDs returned identical IAQ measurement fields. Independent AirQ readings cannot be guaranteed on that device/firmware combination.

### Validation

- GitHub Actions: Python compilation, HTTP transport tests and JSON manifest validation passed.
- Installed and exercised in Home Assistant `2026.12.2`; manual tests on the installation observed improved response to HVAC commands. No quantitative latency benchmark was recorded.

## 1.10.1-lab.31 - Preserve power state during setpoint-only updates

### Fixed

- Scoped one-zone HVAC readbacks now merge returned fields into the cached zone instead of replacing the complete zone record.
- A setpoint-only write preserves the previously confirmed zone power state. It cannot change the Home Assistant climate state to ON because the readback omitted or inconsistently returned the `on` field.
- Explicit power/mode writes continue to update the power state from their own confirmed readback.
- Other cached zone fields and unrelated zones remain intact.

### Validation

- GitHub Actions must pass Python compilation, the unit test suite and JSON manifest checks before physical-device testing.
- Rapid setpoint changes while OFF must be verified on the real Local API WebServer and Blueface.

## 1.10.1-lab.30 - Confirm writes with a one-zone HVAC readback

### Changed

- After a one-zone HVAC PUT, the confirmation request now uses POST /api/v1/hvac with the exact positive systemID and zoneID for the affected zone.
- The scoped response is merged into the existing coordinator snapshot; other zones and cached system/IAQ metadata are preserved.
- The regular periodic all-zones HVAC and IAQ polling cycle remains unchanged.
- Debug logs now record scoped HVAC PUT/POST request bodies, the relevant returned zone fields, and expected-versus-actual readback values.
- The existing eight-attempt, 500 ms readback window is retained for writes that require confirmation.

### Validation

- GitHub Actions must pass Python compilation, the unit test suite and JSON manifest checks before physical-device testing.
- The WebServer-specific POST response and rapid ON/OFF/setpoint behavior still require verification on the real Local API installation.

## 1.10.1-lab.29 - Confirm HVAC write readbacks before publishing state

### Fixed

- Setpoint, power and operating-mode writes now retry the immediate HVAC readback up to eight times at 500 ms intervals.
- The coordinator publishes the post-write snapshot only after the target zone reports the requested setpoint, power state or mode.
- If the WebServer does not confirm the requested state within the retry window, the write reports a confirmation error and the previous coordinator snapshot is retained instead of publishing an unconfirmed state.

### Validation

- GitHub Actions must pass Python compilation, the unit test suite and JSON manifest checks before physical-device testing.
- The retry behavior and the WebServer's read-after-write timing still require verification on the real Local API installation.

## 1.10.1-lab.28 - Serialize climate state decisions with HVAC writes

### Fixed

- Zone climate ON/OFF and mode actions no longer skip a request based on the entity's cached coordinator snapshot before entering the serialized HVAC command queue.
- The coordinator validates that the zone exists and that its current mode is known before enabling it, after earlier queued commands have completed and refreshed the state.
- Repeated requests may result in an idempotent one-zone write; payload allow-lists and response validation remain unchanged.

### Validation

- GitHub Actions must pass Python compilation, the unit test suite and JSON manifest checks before physical-device testing.
- Rapid ON/OFF sequencing and preservation of the setpoint across power transitions still require verification against the Local API WebServer in Home Assistant.

## 1.10.1-lab.27 - Serialized HVAC commands and periodic refresh protection

### Changed

- Serializes all eight supported one-zone HVAC write methods so operations cannot overlap, including response validation and the confirmation refresh when requested.
- Keeps each HVAC command marked as pending for the complete operation, deferring additional IAQ polling while the command is active.
- Skips a periodic refresh that starts while a command is active. If a command starts during a periodic refresh, that refresh does not publish its potentially outdated HVAC snapshot.
- Preserves the existing HTTP transport lock, write payloads, response validators and entity identifiers.

### Validation

- Python compilation, `unittest` discovery and JSON manifest checks must pass before physical-device testing.
- Actual command sequencing and climate-state behavior still require verification against the Local API WebServer in Home Assistant.

## 1.9.1-lab.26 - Faster HVAC command response

### Changed

- HVAC PUT commands are marked as pending before waiting for the serialized HTTP transport.
- Periodic IAQ polling stops starting additional IAQ requests while an HVAC command is pending; an already-running request is allowed to finish. If an IAQ cycle is deferred partway through, the previous valid IAQ values are retained and are not marked unavailable.
- Post-write confirmation now performs an HVAC-only refresh and updates the climate entities without waiting for the three per-system IAQ reads.
- Regular scheduled refreshes continue to collect IAQ data as before.
- Existing write validation, payloads, entity IDs, the serialized HTTP transport, and Cloud API behavior are preserved.

### Validation

- The GitHub Actions validation checks Python compilation, HTTP transport tests, and JSON manifests.
- Physical WebServer response times and command latency still require testing in Home Assistant.

## 1.9.1-lab.25 - Local API polling interval slider

### Changed

- Replaced the Local API scan-interval numeric field with a slider from 5 to 60 seconds, in 1-second steps.
- Kept the Local API default interval at 60 seconds.
- Enforced the 5–60-second range in the Local coordinator as well as in the options form.
- Left Cloud API scan-interval options and coordinator behavior unchanged.
- Kept the existing serialized request flow and the HVAC/IAQ endpoints and payloads unchanged.

### Validation

- Automated validation must pass before testing on the physical WebServer.
- The 5-second setting is a test boundary, not a recommendation for permanent operation.

## 1.9.1-lab.24 - Local API 30-second polling interval test

### Changed

- Lowered the configurable minimum Local API polling interval from 60 to 30 seconds.
- Kept the default Local API interval at 60 seconds; 30 seconds must be selected manually in integration options for the test.
- Kept the Cloud API minimum and default intervals unchanged.
- Kept the existing serialized request flow and the HVAC/IAQ endpoints and payloads unchanged.

### Validation pending on the real WebServer

- Test at 30 seconds and observe response times, HTTP failures, WebServer errors (including C-02), and Home Assistant entity availability.
- Do not reduce the interval further until the 30-second test is completed.

## 1.9.1 - Stable release

This release promotes the tested Airzone Control development line to the stable `1.9.1` version.

### Included functionality

- Local API support for Airzone WebServer/Aidoo devices, including multi-system HVAC data and per-zone climate entities.
- Restricted one-zone HVAC operations for setpoint, power, advertised mode, fan speed, Sleep timer, heating/cooling stages and Eco-Adapt, with response validation/readback where implemented.
- Dynamic sensors and selects for capabilities reported by the connected equipment. Antifreeze remains a read-only status.
- Read-only Cloud API profiles for supported climate, IAQ, energy and auxiliary devices.
- Per-system IAQ response diagnostics, with the existing diagnostic redaction retained.
- Existing entity identifiers and unique IDs are preserved through the release line.

### Validation and known limitations

- Python compilation, HTTP transport tests and JSON manifest validation passed in the GitHub Actions workflow for the release source commit.
- The integration was installed and exercised in Home Assistant `2026.12.2`.
- On the tested Local API WebServer (`1.80`, firmware `4.21`), direct GET and POST requests for system IDs 1, 2 and 3 returned identical IAQ measurement fields, including when `iaqsensorID` was set to 0 or 1. The same behavior was present in the raw responses captured by the integration. This is documented as a WebServer/device limitation; independent IAQ readings cannot be guaranteed for this combination.
- Cloud API remains read-only. Local API capabilities vary by WebServer/Aidoo model and firmware.

## 1.9.1-lab.23 - Per-system IAQ response diagnostics

### Added

- Support diagnostics now include the decoded IAQ response for each individual system request, captured before response normalization and coordinator mapping.
- Request identifiers and per-system payloads are recorded without changing the HTTP method, request parameters, polling order, or IAQ entity identifiers.
- The existing diagnostics redaction continues to remove names and other identifying fields from captured responses.

### Validation pending on the real installation

- Compare the raw responses for systems 1, 2 and 3 with the normalized IAQ records to determine where identical readings originate.

## 1.9.1-lab.22 - Per-system AirQ selection

### Fixed

- Local IAQ polling now uses `POST /api/v1/iaq` with each system's `systemID` and `iaqsensorID: 0`, allowing the WebServer to resolve the AirQ associated with that system.
- Sensor ID zero is permitted only when the `systemID` is positive.
- Global polling with `systemID: 0, iaqsensorID: 0` remains blocked.
- IAQ data remains separated by the actual identifiers returned by the WebServer.
- The HVAC zone `aq_quality` sensor and existing entity unique IDs are unchanged.

### Validation pending on the real installation

- Confirm that systems 1, 2 and 3 return readings from their respective AirQ sensors.
- Confirm that periodic polling does not cause WebServer communication errors.

## 1.9.1-lab.21 - Per-system IAQ polling

### Fixed

- Changed local AirQ polling from `GET /api/v1/iaq` to individual `POST /api/v1/iaq` requests per system and sensor.
- Each request sends only positive `systemID` and `iaqsensorID` identifiers.
- Global polling with `systemID: 0, iaqsensorID: 0` remains disabled.
- IAQ data continues to be stored independently by identifier pair. The HVAC zone `aq_quality` sensor is unchanged.

### Validation pending on the real installation

- Confirm that the AirQ sensors on systems 1, 2 and 3 return their own readings.
- Confirm that periodic polling does not cause WebServer communication errors.

## 1.9.1-lab.20 - Clarified air quality entity names

### Fixed

- Clarified the entity names for zone air quality (aq_quality), the AirQ IAQ index (iaq_index) and AirQ textual air quality (air_quality_text).
- Kept the existing entity keys, unique IDs, data sources and polling behavior unchanged.

# Changelog

## 1.9.1-lab.19 - Ionization parameters

### Added

- Per-zone "Ionization mode" selector when the WebServer HVAC payload reports a recognized `aq_mode` value: 0 Off, 1 On or 2 Auto.
- Numeric sensors for the lower and upper ionization thresholds when HVAC returns `aq_thrlow` and `aq_thrhigh`.
- The mode write sends only `systemID`, `zoneID` and `aq_mode` through `PUT /api/v1/hvac`. A subsequent HVAC read verifies the requested value and confirms that zone power remains unchanged.

### Note

- Thresholds are exposed as read-only sensors: the reviewed documentation identifies them as integers but does not specify a safe adjustment range here.
- The selector is omitted when a zone does not publish `aq_mode` or reports an unsupported code. Air quality `aq_quality` and the `/iaq` sensor data remain separate entities.

## 1.9.1-lab.18 - Antifreeze retained as read-only status

### Fixed

- Removed the experimental Antifreeze switch because the WebServer returned HTTP 200 to the PUT, but the subsequent HVAC readback confirmed that the field had not changed.
- Removed `antifreeze` from the write allow-list. The parameter is not listed among the Local API's documented PUT fields.
- Kept the per-zone binary sensor and renamed it `Antifreeze protection status`.
- The local laboratory profile no longer loads the Switch platform, which had only been enabled for the Antifreeze write attempt.

### Note

- Antifreeze remains read-only through the documented Local API. No Home Assistant control is exposed until a compatible and verifiable write path is available.

## 1.9.1-lab.17 - Per-zone Antifreeze control

### Added

- Independent "Antifreeze protection" switch for each zone that reports the `antifreeze` field.
- The switch sends only `systemID`, `zoneID` and `antifreeze` (0/1) through `PUT /api/v1/hvac`.
- After the acknowledgement, a fresh HVAC read verifies the requested state and confirms that the zone power state did not change.
- In the experimental local profile, the Switch platform exposes only this control; other system switches remain disabled.

### Validation pending

- Antifreeze writes are implemented by a community openHAB binding, but `antifreeze` is absent from the PUT parameter table in the official Local API manual reviewed. Real WebServer validation is required before considering it confirmed.

## 1.9.1-lab.16 - Local IAQ polling and CAI state

### Added

- Local IAQ sensor polling through `GET /api/v1/iaq`, using numeric `systemid` and `iaqsensorid` parameters.
- Polling is restricted to the IAQ endpoint and positive identifiers; generic GET access and IAQ writes remain disabled.
- Sensor IDs declared by `num_airqsensors` are queried. If the WebServer does not provide that count, only IAQ sensor ID 1 is probed.
- IAQ responses may be returned as `data`, `systems`, a list, or a direct record.
- IAQ entities are also added when a later poll discovers the sensor; reloading the integration is not required.
- `iaq_mode_vent` is exposed as a numeric code; its values are not translated until the enum is verified.

### Fixed

- The zone `aq_quality` sensor displays `Bueno` when the received value is `1`. Other codes remain numeric until their mapping is verified.

### Validation pending

- IAQ polling must be tested against the real WebServer. The route and query parameters are based on community Local API examples; compatibility with all firmware versions is not assumed.

## 1.9.1-lab.15 - Eco-Adapt state labels and temperature unit name

### Fixed

- The Eco-Adapt sensor maps the internal values `off`, `manual`, `a`, `a_p` and `a_pp` to the visible states Off, Manual, Eco, Eco+ and Eco++.
- The Eco-Adapt sensor is named `Eco-Adapt mode`.
- The `units` sensor is named `Temperature unit`; its state continues to report °C or °F.

## 1.9.1-lab.14 - Fix Eco-Adapt transport write gate

### Fixed

- The central HTTP layer now includes Eco-Adapt in its strict write allow-list.
- The accepted payload contains exactly `systemID`, `zoneID` and `eco_adapt`; additional fields remain rejected.
- The target zone must exist, expose `eco_adapt` and have a valid current power state before the PUT is allowed.
- The follow-up HVAC read remains in place to verify the written value and unchanged `on` state.

### Test note

- Version `lab.13` added the selector and dedicated writer, but the central HTTP layer rejected the payload before sending it. This version fixes that omission.
- Actual write compatibility with the WebServer still requires testing after the local gate is passed.

## 1.9.1-lab.13 - Per-zone Eco-Adapt selector

### Added

- Independent Eco-Adapt selector for each zone where the Local API exposes `eco_adapt`.
- Options: Off, Manual, Eco, Eco+ and Eco++.
- Write via `PUT /api/v1/hvac` with the exact fields `systemID`, `zoneID` and `eco_adapt`.
- The operation does not send `on` and does not modify the HVAC mode or control stage.
- After the PUT acknowledgement, a fresh HVAC read verifies the applied value and unchanged zone power state.
- Accepted values are restricted to `off`, `manual`, `a`, `a_p` and `a_pp`.

### Validation pending

- Eco-Adapt write support is based on community reports of the Local API and must be tested against a real WebServer.
- The write is not automatically repeated if the subsequent readback does not confirm the requested value.

## 1.9.1-lab.12 - Stage acknowledgement and entity names

### Fixed

- Support for Airzone's documented lowercase field names: `heatstage`, `coldstage`, `heatstages` and `coldstages`, while retaining compatibility with camelCase variants seen in some payloads.
- Stage selectors now use translated names, `Heating stage` and `Cooling stage`, instead of displaying only the zone name.
- The Sleep value sensor now uses the translated label `Sleep timer`.
- Stage confirmation no longer depends on the immediate PUT response containing one fixed data structure. After the acknowledgement, a fresh HVAC POST read verifies the applied stage and unchanged `on` state.
- If the readback does not confirm the requested change, Home Assistant reports that verification failed; the PUT is not automatically repeated.

### Validation pending

- The correction must be tested against the real WebServer before stage writes can be considered validated.

## 1.9.1-lab.11 - Per-zone control stages

### Added

- Separate per-zone heating-stage and cooling-stage selectors.
- Air, Radiant and Combined options, limited to the stage capabilities advertised by the Local API.
- One-zone writes using only `heatstage` or `coldstage`, without sending or changing the `on` state.
- Validation of the target zone, advertised capability, requested stage, WebServer acknowledgement and unchanged power state.

### Limitations

- Selectors are created only when the zone reports both its active-stage and available-stage fields.
- HVAC operating mode (Heat/Cool) and control stages are independent controls.
- Real WebServer validation is still required.

## 1.9.1-lab.10 - Sleep entity naming

### Fixed

- The Sleep selector now uses the translatable entity name `Sleep mode`.
- Home Assistant combines the zone name and function, generating IDs such as `select.zone_name_sleep_mode`.
- Existing integration-generated IDs are migrated automatically only when they have not been customized and the target ID is available.
- The internal unique ID and Sleep write behavior remain unchanged.

## 1.9.1-lab.9 - Per-zone Sleep control

### Added

- Per-zone Sleep selector wherever the `sleep` field is exposed.
- Allowed values: off, 30, 60 and 90 minutes.
- Strict write allow-list for `systemID`, `zoneID`, `on` and `sleep`.
- The current `on` value is copied from the latest zone state and must match it; the operation does not request a power-state change.
- Zone validation and WebServer acknowledgement checks for both `sleep` and `on`.

## 1.9.1 - 2026-09-15

### Added

- Restart-safe cumulative imported and returned energy sensors for the Cloud
  energy clamp, including per-phase counters.

### Fixed

- Airzone interval energy fields are now identified as last-hour readings
  instead of lifetime counters, preventing invalid negative statistics.
- Clamp power fields now use watts, matching the values returned by the Cloud
  API.

## 1.9.0 - 2026-08-01

### Added

- Automatic discovery of Local API controllers through Zeroconf, while keeping manual IP configuration available.
- Reauthentication flow for renewing Cloud API entry credentials.
- TLS verification option for Local API connections; it remains enabled by default.
- Independent option to register the integration driver on compatible devices; it remains disabled by default.
- Additional transport and source-status information in support diagnostics.

### Changed

- HTTP connections reuse the Home Assistant managed session and follow the current config-entry lifecycle.
- Entity availability reflects the state of its specific source: HVAC, IAQ, webserver or Cloud device.
- Cloud installation discovery supports paginated results.
- The `complement_local` and `custom` Cloud profiles require at least one selected device before saving.
- The configurable minimum polling interval is `5` seconds for Local API and `15` seconds for Cloud API; the default Cloud value remains `30` seconds.
- Optional entities are created only when the device provides their corresponding fields.
- Mode, fan-speed and air-quality states use stable identifiers and Home Assistant translations.
- English is now the fallback language when a translation is unavailable.
- Cloud energy counter state classes have been adjusted to match the meaning of each field.
- The system switch turns all its zones on or off, and follow-master mode restores its last state after a restart.

### Fixed

- HVAC activity calculation for zone, system and group thermostats now uses the actual demand reported by the device.
- Valid numeric zero values are preserved in sensors and Cloud data.
- Last valid state is retained without presenting a source as available when its update has failed.
- Logical groups, zone references and duplicate identifiers are validated before options are saved.
- Duplicate tasks are avoided while synchronizing zones with the master zone.
- Transport selection and periodic device metadata refresh have been improved.
- Corrected the Zeroconf discovery patterns in the manifest.

### Notes

- Cloud API remains read-only.
- Files generated for support omit configuration data and identifiers that are not needed to analyze integration behavior.
- HTTP response logging has been simplified to retain only the information needed for troubleshooting.

## 1.8.0 - 2026-05-05

### Added

- First public Cloud API phase.
- New Cloud API config flow with email/password authentication.
- Cloud profiles:
  - `full`: expose all supported Cloud categories.
  - `complement_local`: complement an existing Local API entry with Cloud-only devices.
  - `custom`: manually choose Cloud categories and devices.
- Cloud category filters:
  - `climate_zones`
  - `energy`
  - `iaq`
  - `acs`
  - `aux`
- Cloud device selection by stable `cloud_device_id`.
- Cloud energy meter support for `az_energy_clamp`.
- Cloud IAQ support for `az_airqsensor`.
- Cloud IAQ field mapping for CO2, TVOC, pressure, PM1.0, PM2.5, PM10, IAQ score and textual quality.
- Cloud energy meter mapping for imported/returned energy, per-phase energy, power, current and voltage.
- Read-only Cloud climate entities when Cloud climate zones are enabled.
- Option to include or hide IAQ sensors linked to Cloud systems/zones.
- Support for running Local API and Cloud API entries side by side without unique ID collisions.

### Changed

- Cloud entries default to a conservative `30` second polling interval.
- Complementary Cloud entries no longer expose the Cloud webserver device when climate zones are disabled, avoiding duplicated Webserver/Flexa devices.
- Cloud IAQ and Cloud energy meter data keep the last valid state when a single Cloud status fetch fails or returns incomplete data.
- Cloud device selection is no longer preselected by default in complementary/custom profiles.
- Leaving Cloud device selection empty in complementary/custom profiles publishes no Cloud devices for that entry.
- Cloud zone/system device info now uses Cloud-oriented models instead of Local API model names.
- Diagnostics redact email and Cloud user/installation/webserver/device identifiers.
- Cloud identifiers are no longer exposed as entity attributes for IAQ and energy meter sensors.
- Translation files now include all new Cloud config/options keys; secondary languages may use English fallback text until reviewed.

### Fixed

- Restored the `open_window` binary sensor when the Local API exposes it.
- IAQ ventilation binary sensor now uses explicit `needs_ventilation` / `need_ventilation` fields before falling back to the CO2 threshold heuristic.
- Cloud complementary mode can expose energy/IAQ devices without creating duplicated thermostats or webserver entities.

### Notes

- Cloud API write support is intentionally disabled in this release.
- `select`, `switch` and `button` entities are not created for Cloud entries.
- Energy Dashboard classification for some Cloud meter fields may change later once Airzone counter reset behavior is confirmed.

## 1.7.0 - 2026-04-12

### Added

- Local API compatibility layer for newer Airzone schemas and prefixes.
- System sensors: `energy_consump`, `energy_produced`, `power_gen_heat`, `consumption_ue`.
- Zone sensors: `battery`, `coverage`, `sleep`, `aq_quality`, `acs_temp`, `acs_setpoint`.
- Zone selects: `sleep`, `slats_vertical`, `slats_horizontal`, `slats_vswing`, `slats_hswing`, `erv_mode`.
- Binary sensors: `battery_low`, `antifreeze`.
- ACS/DHW switches: `acs_power`, `acs_powerful`.
- English and Spanish translations for the new entities.

### Changed

- System data is now populated in the coordinator and exposed through `get_system()`.
- Version detection now uses `POST /version`.
- Conservative `/integration` driver registration is attempted when supported.
- New entities are created dynamically only when the hardware exposes the required fields.

## 1.6.2 - 2025-12-31

### Added

- Diagnostics download from the device page.
- Debug attributes for `systemID`, `zoneID` and `group_id` where applicable.
- More device information when provided by the API, including serial number and firmware version.
- Human-readable error descriptions.
- Restored long-term statistics metadata for regular and IAQ sensors.

### Fixed

- Master thermostat shows ON when at least one zone is ON.
- Master target temperature updates no longer power zones on.
- Hotel buttons are more reliable.
- Avoid update loop errors when an entity has no `zone_id`.

## 1.6.1 - 2025-12-21

### Fixed

- Global Mode now matches the Airzone app behavior.
- Stop/Off applies global Stop mode and forces all zones off.
- Heat/Cool/Fan/Dry/Auto changes only the global mode without powering zones on.
- Zone UI shows only valid options when Global Mode is stopped.

## 1.6.0

- Added zone thermostats, master thermostat, group thermostats and extra entities depending on the installation.

## 1.5.1

- Internationalization updates and new languages.

## 1.5.0

- Added per-zone selects, Global Mode select, Webserver sensors and Hotel buttons.

