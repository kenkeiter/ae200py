# ae200py

Async Python client for the Mitsubishi AE-200 centralised HVAC controller.

Communicates over the AE-200's WebSocket interface to read system status, monitor zones in real time, and control individual indoor units (IC), Lossnay/ERV units (LC), and DDC units (DC).

## Requirements

- Python 3.14+
- Network access to an AE-200 controller

## Installation

```sh
poetry install
```

## Quick start

```python
import asyncio
from ae200 import AE200, IndoorMode, FanSpeed

async def main():
    async with AE200("172.20.100.4") as ae:
        await ae.connect(password="mypassword")

        # Print every zone
        for zone in ae.zones.values():
            print(f"{zone.name}: {zone.drive.value} @ {zone.zone_temperature}")

        # Change an indoor zone to heat mode at 24 °C
        for zone in ae.indoor_zones.values():
            await zone.update(mode=IndoorMode.HEAT, heating_c=24.0)

asyncio.run(main())
```

## API overview

### `AE200`

The main client. Connect with `async with` and call `connect()` to authenticate:

```python
async with AE200("192.168.1.100", port=80) as ae:
    await ae.connect(user="administrator", password="secret")

    print(ae.model)             # "AE-200A"
    print(ae.firmware_version)  # "7.98"
    print(ae.serial_number)     # "00000-000"
```

### Zones

After connecting, `ae.zones` is a dict of `Zone` objects keyed by group number. Typed accessors provide narrowed views:

```python
ae.zones            # dict[int, Zone]         — all zones
ae.indoor_zones     # dict[int, IndoorZone]   — IC only
ae.lossnay_zones    # dict[int, LossnayZone]  — LC only
ae.ddc_zones        # dict[int, DdcZone]      — DC only
```

All zone types share base properties:

```python
zone.name               # "FC1-1 ROOM 204"
zone.zone_type          # ZoneType.IC
zone.drive              # DriveMode.ON
zone.zone_temperature   # 22.5
zone.error              # False
zone.filter_sign        # True
```

`IndoorZone` adds mode, setpoints, fan, air direction, and ventilation:

```python
zone.mode               # IndoorMode.HEAT
zone.setpoint_heating   # 24.0
zone.setpoint_cooling   # 21.5
zone.fan_speed          # FanSpeed.HIGH
zone.air_direction      # AirDirection.SWING
zone.ventilation        # False
```

`LossnayZone` adds mode and fan:

```python
zone.mode               # LossnayMode.HEAT_RECOVERY
zone.fan_speed          # FanSpeed.LOW
zone.fan_speed_steps    # 2
```

`DdcZone` supports only `turn_on()` / `turn_off()`.

### Control

Each zone type exposes an `update()` method with type-appropriate parameters:

```python
from ae200 import IndoorMode, LossnayMode, FanSpeed, AirDirection, DriveMode

# Indoor zones
await zone.update(drive=DriveMode.ON)
await zone.update(mode=IndoorMode.COOL, cooling_c=21.0)
await zone.update(fan_speed=FanSpeed.MID2, air_direction=AirDirection.HORIZONTAL)
await zone.update(ventilation=True)

# Lossnay zones
await zone.update(mode=LossnayMode.BYPASS, fan_speed=FanSpeed.HIGH)

# All zones
await zone.turn_on()
await zone.turn_off()
```

Or use the convenience methods:

```python
# IndoorZone
await zone.set_mode(IndoorMode.HEAT)
await zone.set_temperature(heating_c=24.0, cooling_c=21.5)
await zone.set_fan_speed(FanSpeed.LOW)
await zone.set_air_direction(AirDirection.SWING)
await zone.set_ventilation(False)

# LossnayZone
await zone.set_mode(LossnayMode.BYPASS)
await zone.set_fan_speed(FanSpeed.HIGH)
```

All temperature arguments use Celsius (indicated by the `_c` suffix) — this matches the AE-200 protocol's native unit regardless of the display unit configured on the controller. All parameters are validated against the zone's capabilities before sending. Invalid requests raise `ValueError`.

### Capabilities

`IndoorZone` exposes its hardware capabilities:

```python
zone.supports_auto          # True
zone.supports_dry           # True
zone.supports_swing         # True
zone.supports_ventilation   # False
zone.fan_speed_steps        # 4
zone.temperature_range_heating  # (19.0, 28.0)
zone.temperature_range_cooling  # (19.0, 30.0)
zone.deadband               # 2.5
```

## Examples

The `examples/` directory contains ready-to-run scripts. All examples read connection credentials from environment variables:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `AE200_HOST` | yes | | Hostname or IP of the AE-200 |
| `AE200_PASSWORD` | yes | | Login password |
| `AE200_USER` | no | `administrator` | Login username |
| `AE200_PORT` | no | `80` | WebSocket port |

Set these in your shell or in a `.envrc` file (with [direnv](https://direnv.net/)).

### system_info.py

Prints system details and full status for every zone:

```sh
poetry run python examples/system_info.py
```

### set_temperature.py

Sets the heating and/or cooling setpoint for a specific indoor zone:

```sh
poetry run python examples/set_temperature.py --zone 1 --heating 24.0
poetry run python examples/set_temperature.py --zone 1 --cooling 21.5
poetry run python examples/set_temperature.py --zone 1 --heating 24.0 --cooling 21.5
```

## Tests

```sh
poetry run pytest
```

## License

MIT
