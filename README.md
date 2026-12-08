> **Experimental branch: `experimental-ha-2026.12`.** The Local API profile reads HVAC data through a single `POST /api/v1/hvac` request over HTTP port `3000`, with a minimum interval of 60 seconds. Its allow-listed one-zone writes cover the setpoint, power state, advertised HVAC mode, fan speed and Sleep timer. Heating and cooling control stages are exposed as separate per-zone selectors only when the Local API reports the corresponding current and available-stage fields. Stage writes send only `systemID`, `zoneID` and one of `heatstage` or `coldstage`; the requested value must be within the stage capability advertised for that zone. The response is checked for the target zone, selected stage and unchanged `on` state. IAQ, driver registration, groups, master thermostat and all other writes remain blocked. IAQ and WebServer metadata are not polled. This branch is for incremental Local API testing and is not a replacement for the full `1.9.1` integration. The Cloud path is outside this test.

# Airzone Control for Home Assistant

> **Experimental branch: `experimental-ha-2026.12`.** The Local API profile makes one `POST /api/v1/hvac` read request over HTTP port `3000`, with a minimum interval of 60 seconds. The only permitted writes are `PUT /api/v1/hvac` to change the `setpoint` of one existing zone (with temperature bounds validated) and to set `on` to `0` or `1` for one zone. The HVAC selector exposes `OFF` and the modes that the Airzone API advertises as supported for each zone. Selecting another mode sends only `systemID`, `zoneID`, `mode` and `on=1`, after local validation against the zone's advertised modes and validation of the WebServer response. The fan speed selector accepts only values advertised by the API for that zone and writes only `systemID`, `zoneID`, `speed` and `on=1`. A per-zone Sleep selector is exposed wherever the `sleep` field exists, with values `0`, `30`, `60` and `90`; it is named `Sleep mode` and uses the zone name when generating its entity ID. Its write includes the zone's current `on` state so the command does not change zone power. IAQ, driver registration, groups, master thermostat and all other write fields remain blocked. IAQ and WebServer metadata are not polled. This branch is exclusively for communication, setpoint, one-zone on/off, zone-specific HVAC mode, fan speed and Sleep timer testing; it is not a replacement for the full `1.9.1` integration. The Cloud path is outside this test.


Airzone Control is an **unofficial** Home Assistant custom integration for Airzone installations.

It supports two connection modes:

- **Local API**: the recommended path for day-to-day HVAC control through an Airzone Webserver or Aidoo device on your LAN.
- **Cloud API**: optional **read-only** support for devices that are only available through Airzone Cloud, such as cloud energy meters and Wi-Fi IAQ sensors.

The integration is designed for installations with multiple zones, IAQ sensors, and, when needed, several Airzone devices in the same Home Assistant instance.

## Current Status

Version `1.9.1` improves reliability, configuration and entity availability for both Local API and Cloud API:

- Cloud entities are read-only.
- Cloud write actions are disabled.
- Local API can be discovered automatically through Zeroconf or configured manually by IP.
- Cloud entries can request credential renewal from Home Assistant.
- TLS verification is enabled by default and can be adjusted for compatible local devices.
- Integration driver registration is optional and disabled by default.
- Each entity's availability reflects the state of the source providing its data.
- The default Cloud polling interval is `30` seconds.
- Cloud clamp power uses the correct watt scale. Hourly energy readings are
  identified explicitly, and separate persistent cumulative counters are
  provided for Home Assistant energy statistics.

Recommended mixed setup:

- Use **Local API** for thermostats and locally attached IAQ sensors.
- Add a **Cloud API** entry only for cloud-only devices.
- Use the Cloud profile **Complement Local API** and select the exact Cloud devices to expose.

## Highlights

- Local zone thermostats.
- Master thermostat per system.
- Optional group thermostats.
- Dynamic sensors, selects, switches and buttons depending on what your hardware exposes.
- IAQ sensors: CO2, TVOC, PM2.5, PM10, pressure, score/index and text quality where available.
- Webserver diagnostics: firmware, Wi-Fi quality, RSSI, channel and connectivity where available.
- Cloud energy meters.
- Cloud Wi-Fi IAQ sensors.
- Multiple config entries, so Local API and Cloud API can coexist without unique ID collisions.
- Support diagnostics with transport and source-status information.

## Requirements

For Local API:

- Airzone Webserver, Airzone Hub, Aidoo Pro or Aidoo Pro Fancoil exposing Local API v1.
- Home Assistant must be able to reach the device IP.
- Default Local API port: `3000`.

For Cloud API:

- An Airzone Cloud account.
- Cloud devices visible in that account.
- Internet access from Home Assistant to Airzone Cloud.

Important: controllers such as Flexa 3 by themselves may not expose the Local REST API. You usually need a Webserver/Aidoo device for Local API access.

## Installation

### HACS

**Important:** the experimental `experimental-ha-2026.12` branch is not the repository's default branch; `master` remains unchanged. To install the laboratory variant through HACS, add `JoC4S/airzone_control-lab` as a custom repository, enable pre-releases, and select release `1.9.1-lab.11`. Do not select the stable `1.9.1` version.

### Manual

Copy the integration folder into your Home Assistant configuration:

```text
config/
  custom_components/
    airzone_control/
      __init__.py
      manifest.json
      config_flow.py
      const.py
      coordinator.py
      airzone_http.py
      coordinator_cloud.py
      climate.py
      sensor.py
      binary_sensor.py
      select.py
      switch.py
      button.py
      translations/
```

Then restart Home Assistant.

## Configuration

Add the integration from:

**Settings -> Devices & services -> Add integration -> Airzone Control**

You will be asked to choose a connection type.

### Local API

Use this for the main HVAC installation.

Fields:

- **Host**: IP address of the Airzone Webserver/Aidoo device.
- **Port**: usually `3000`.

This branch uses HTTP only on port 3000 and the fixed `/api/v1` prefix. It does not probe alternative prefixes or use HTTPS.

Network discovery uses one probe request to the WebServer endpoint. Cyclic data polling uses a single POST request to HVAC.

### Cloud API

Use this when you need devices that are not available through the Local API.

Fields:

- Airzone Cloud email.
- Airzone Cloud password.
- Cloud profile.
- Categories/devices to expose.

Cloud profiles:

- **Use all Cloud API devices**: exposes all supported Cloud categories.
- **Complement Local API**: intended for Local + Cloud mixed installations. It enables energy and IAQ categories and lets you choose exact Cloud devices.
- **Custom**: lets you choose categories and devices manually.

For a Local + Cloud installation, choose **Complement Local API** and select only the Cloud energy meter or Wi-Fi IAQ sensors you actually want. Complementary and custom profiles require at least one selected device before saving.

If Airzone Cloud rejects credentials that previously worked, Home Assistant can renew them through the reauthentication flow without creating a new entry.

## Options

Open:

**Settings -> Devices & services -> Airzone Control -> Configure**

Common options:

- Polling interval.
- Logical zone groups.
- Cloud profile and Cloud category/device filters for Cloud entries.
- TLS verification for Local API entries.
- Optional integration driver registration on compatible devices.

The minimum interval is `5` seconds for Local API and `15` seconds for Cloud API. Cloud API keeps a default value of `30` seconds.

Saving options reloads the integration automatically.

## Group Thermostats

Groups let you create one thermostat entity that controls several Local API zones.

Easy UI:

- Set a group name.
- Select the zones.
- Save options.

Advanced JSON example:

```json
[
  {
    "id": "day_area",
    "name": "Day area",
    "zones": ["1/3", "1/4", "1/5"]
  },
  {
    "id": "night_area",
    "name": "Night area",
    "zones": ["1/1", "1/2"]
  }
]
```

## Entities

Local API can expose:

- Zone climate entities.
- Master system climate entities.
- Group climate entities.
- Zone temperature, setpoint, mode, fan speed, sleep and slat controls where available.
- System sensors and switches.
- Webserver sensors.
- IAQ sensors and ventilation entities.
- Hotel-style buttons to turn all zones on/off where supported.

Cloud API can expose:

- Read-only climate zones when enabled.
- Cloud IAQ sensors.
- Cloud energy meter sensors. Interval readings are exposed as last-hour
  values, while separate persistent total sensors accumulate each dated period
  once and are suitable for Home Assistant energy statistics.
- Cloud ACS/auxiliary data where supported by the integration.

## Diagnostics

Files generated for support omit configuration data and identifiers that are not needed to analyze integration behavior. They include technical source and transport status to help troubleshoot issues.

Internal identifiers may still be used inside Home Assistant to keep entities and filters stable, but they are not included in the support file when they are not needed for analysis.

## Known Limitations

- Cloud API support is read-only in this release.
- Cloud write support is intentionally disabled until it is validated safely.
- Cloud polling should stay conservative. The public default is `30` seconds.
- The integration follows the period timestamp supplied by Airzone when
  accumulating clamp energy. An interval can be missed if Home Assistant and
  the Cloud connection remain unavailable for the whole period.
- Not every Airzone device exposes the same Local API fields; entities are created dynamically when fields exist.

## Troubleshooting

- **Local API does not connect**: use the Webserver/Aidoo IP, not the controller IP. Check port `3000`, firewall/VLAN rules and the `/webserver` endpoint.
- **Device is not discovered**: add it manually by IP. mDNS discovery may be blocked by the network.
- **Missing entities**: the connected device may not expose those fields.
- **Duplicate thermostats after adding Cloud**: use the Cloud profile **Complement Local API** and disable/select Cloud devices carefully.
- **Cloud IAQ or energy becomes unavailable**: increase the Cloud polling interval and check Airzone Cloud availability.

## Compatibility

Known useful Local API targets:

- Airzone Webserver / Hub / 5G / Wi-Fi webserver.
- Aidoo Pro.
- Aidoo Pro Fancoil.

Known Cloud device families currently handled:

- `az_zone`, `aidoo`, `aidoo_it`
- `az_airqsensor`
- `az_energy_clamp`
- `az_acs`, `aidoo_acs`
- `az_vmc`, `az_relay`, `az_dehumidifier`

## Translations

Included languages:

- English
- Spanish
- Catalan
- French
- German
- Italian
- Portuguese
- Basque
- Galician
- Dutch

Some new Cloud strings may fall back to English in secondary languages until native translations are reviewed.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)
