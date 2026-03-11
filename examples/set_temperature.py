"""Set the heating and/or cooling setpoint for a zone.

Usage:
    python set_temperature.py --zone 1 --heating 24.0
    python set_temperature.py --zone 1 --cooling 21.5
    python set_temperature.py --zone 1 --heating 24.0 --cooling 21.5

Environment variables:
    AE200_HOST      Hostname or IP of the AE-200 (required)
    AE200_USER      Login username (default: "administrator")
    AE200_PASSWORD  Login password (required)
    AE200_PORT      WebSocket port (default: 80)
"""

import argparse
import asyncio
import os
import sys

from ae200 import AE200, IndoorZone


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Set heating/cooling setpoint for an AE-200 zone.",
    )
    parser.add_argument(
        "--zone", type=int, required=True,
        help="Zone group number",
    )
    parser.add_argument(
        "--heating", type=float, default=None, dest="heating_c",
        help="Heating setpoint (Celsius)",
    )
    parser.add_argument(
        "--cooling", type=float, default=None, dest="cooling_c",
        help="Cooling setpoint (Celsius)",
    )
    args = parser.parse_args()
    if args.heating_c is None and args.cooling_c is None:
        parser.error("at least one of --heating or --cooling is required")
    return args


async def main() -> None:
    args = parse_args()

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

        if args.zone not in ae.zones:
            print(f"error: zone {args.zone} not found (available: {sorted(ae.zones)})", file=sys.stderr)
            sys.exit(1)

        zone = ae.zones[args.zone]
        if not isinstance(zone, IndoorZone):
            print(
                f"error: zone {args.zone} is not an indoor unit "
                f"(type: {zone.zone_type.value})",
                file=sys.stderr,
            )
            sys.exit(1)

        print(f"Zone {zone.group}: {zone.name}")
        print(f"  Before: heating={zone.setpoint_heating}, cooling={zone.setpoint_cooling}")

        await zone.update(heating_c=args.heating_c, cooling_c=args.cooling_c)

        print(f"  After:  heating={zone.setpoint_heating}, cooling={zone.setpoint_cooling}")


if __name__ == "__main__":
    asyncio.run(main())
