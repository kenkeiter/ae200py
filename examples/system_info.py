"""Print system information and all zone details from an AE-200 controller.

Environment variables:
    AE200_HOST      Hostname or IP of the AE-200 (required)
    AE200_USER      Login username (default: "administrator")
    AE200_PASSWORD  Login password (required)
    AE200_PORT      WebSocket port (default: 80)
"""

import asyncio
import os
import sys

from ae200 import AE200, IndoorZone, LossnayZone


async def main() -> None:
    host = os.environ.get("AE200_HOST", "")
    user = os.environ.get("AE200_USER", "administrator")
    password = os.environ.get("AE200_PASSWORD", "")
    port = int(os.environ.get("AE200_PORT", "80"))

    if not host:
        print("error: AE200_HOST is not set", file=sys.stderr)
        sys.exit(1)
    if not password:
        print("error: AE200_PASSWORD is not set", file=sys.stderr)
        sys.exit(1)

    async with AE200(host, port=port) as ae:
        await ae.connect(user=user, password=password)

        print("System")
        print(f"  Model:    {ae.model}")
        print(f"  Serial:   {ae.serial_number}")
        print(f"  Firmware: {ae.firmware_version}")
        print(f"  Zones:    {len(ae.zones)}")
        print()

        for zone in ae.zones.values():
            print(f"Zone {zone.group}: {zone.name}")
            print(f"  Type:        {zone.zone_type.value}")
            print(f"  Address:     {zone.address}")
            print(f"  Drive:       {zone.drive.value}")

            temp = zone.zone_temperature
            print(f"  Temperature: {temp if temp is not None else 'n/a'}")

            if isinstance(zone, IndoorZone):
                print(f"  Mode:        {zone.mode.value}")

                sp_heat = zone.setpoint_heating
                sp_cool = zone.setpoint_cooling
                print(f"  Setpoint (heating): {sp_heat if sp_heat is not None else 'n/a'}")
                print(f"  Setpoint (cooling): {sp_cool if sp_cool is not None else 'n/a'}")

                fan = zone.fan_speed
                print(f"  Fan speed:   {fan.value if fan else 'n/a'}")

                direction = zone.air_direction
                print(f"  Air dir:     {direction.value if direction else 'n/a'}")

                print(f"  Ventilation: {'on' if zone.ventilation else 'off'}")

                # Capabilities
                caps = []
                if zone.supports_auto:
                    caps.append("auto")
                if zone.supports_dry:
                    caps.append("dry")
                if zone.supports_fan_mode:
                    caps.append("fan")
                if zone.supports_setback:
                    caps.append("setback")
                if zone.supports_air_direction:
                    caps.append("air-direction")
                if zone.supports_swing:
                    caps.append("swing")
                if zone.supports_ventilation:
                    caps.append("ventilation")
                steps = zone.fan_speed_steps
                if steps:
                    caps.append(f"{steps}-speed fan")
                print(f"  Capabilities: {', '.join(caps) if caps else 'none'}")

                for label, rng in [
                    ("cooling", zone.temperature_range_cooling),
                    ("heating", zone.temperature_range_heating),
                    ("auto", zone.temperature_range_auto),
                ]:
                    if rng:
                        print(f"  Temp range ({label}): {rng[0]}–{rng[1]}")
                db = zone.deadband
                if db is not None:
                    print(f"  Deadband: {db}")

            elif isinstance(zone, LossnayZone):
                print(f"  Mode:        {zone.mode.value}")

                fan = zone.fan_speed
                print(f"  Fan speed:   {fan.value if fan else 'n/a'}")
                steps = zone.fan_speed_steps
                if steps:
                    print(f"  Fan stages:  {steps}")

            print(f"  Filter sign: {'yes' if zone.filter_sign else 'no'}")
            print(f"  Error:       {'yes' if zone.error else 'no'}")
            print(f"  Remote lock: {'yes' if zone.remote_prohibited else 'no'}")

            print()


if __name__ == "__main__":
    asyncio.run(main())
