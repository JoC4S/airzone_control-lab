[Leer en español](CHANGELOG.es.md)

# Changelog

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
