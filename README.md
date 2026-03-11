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
from ae200 import AE200, OperatingMode, FanSpeed

async def main():
    async with AE200("172.20.100.4") as ae:
        await ae.connect(password="mypassword")

        # Print every zone
        for zone in ae.zones.values():
            print(f"{zone.name}: {zone.mode.value} @ {zone.zone_temperature}")

        # Change zone 1 to heat mode at 24 °C
        await ae.update(
            ae.zones[1],
            mode=OperatingMode.HEAT,
            heating_c=24.0,
        )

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

After connecting, `ae.zones` is a dict of `Zone` objects keyed by group number:

```python
zone = ae.zones[1]

zone.name               # "FC1-1 ROOM 204"
zone.zone_type          # ZoneType.IC
zone.drive              # DriveMode.ON
zone.mode               # OperatingMode.HEAT
zone.zone_temperature   # 22.5
zone.setpoint_heating   # 24.0
zone.setpoint_cooling   # 21.5
zone.fan_speed          # FanSpeed.HIGH
zone.air_direction      # AirDirection.SWING
zone.error              # False
zone.filter_sign        # True
```

### Control

Use `ae.update()` to change one or more attributes atomically:

```python
from ae200 import DriveMode, OperatingMode, FanSpeed, AirDirection

await ae.update(zone, drive=DriveMode.ON)
await ae.update(zone, mode=OperatingMode.COOL, cooling_c=21.0)
await ae.update(zone, fan_speed=FanSpeed.MID2, air_direction=AirDirection.HORIZONTAL)
await ae.update(zone, ventilation=True)
```

Or use the convenience methods on `Zone`:

```python
await zone.turn_on()
await zone.set_mode(OperatingMode.HEAT)
await zone.set_temperature(heating_c=24.0, cooling_c=21.5)
await zone.set_fan_speed(FanSpeed.LOW)
await zone.set_air_direction(AirDirection.SWING)
await zone.set_ventilation(False)
```

All temperature arguments use Celsius (indicated by the `_c` suffix) — this matches the AE-200 protocol's native unit regardless of the display unit configured on the controller. All parameters are validated against the zone's capabilities before sending. Invalid requests raise `ValueError`.

### Capabilities

Each zone exposes its hardware capabilities:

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

Sets the heating and/or cooling setpoint for a specific zone:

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
